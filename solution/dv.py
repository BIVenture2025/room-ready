"""dv.py - Dataverse Web API helper (Windows; uses the token of your own `az login`). Set ORG to your environment first.

Never prints or saves a token. Every ensure_* reads first and creates only what is missing (idempotent), so a
re-run after a partial failure changes nothing that already exists. Navigation property names are read from
metadata (nav()), never guessed. ASCII output only.
"""
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

ORG = "https://<yourorg>.crm.dynamics.com"
API = ORG + "/api/data/v9.2/"
LCID = 1033
_tok = {"v": None, "exp": 0.0}
LOG = []


def log(msg):
    msg = str(msg).encode("ascii", "replace").decode("ascii")
    LOG.append(msg)
    print(msg, flush=True)


CONNECT_RETRIES = 8


def token():
    if _tok["v"] and _tok["exp"] - time.time() > 600:
        return _tok["v"]
    az = "az.cmd" if os.name == "nt" else "az"
    out = subprocess.run([az, "account", "get-access-token", "--resource", ORG, "-o", "json"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    j = json.loads(out.stdout or "{}")
    if not j.get("accessToken"):
        raise RuntimeError("NO_TOKEN: " + out.stderr.strip()[:300])
    _tok.update(v=j["accessToken"], exp=float(j.get("expires_on") or time.time() + 900))
    return _tok["v"]


def req(method, path, body=None, solution=None, headers=None, retries=3):
    """Returns (status, parsed_json_or_text, headers). GETs retry on transport errors; writes never repeat."""
    url = path if path.startswith("http") else API + path.lstrip("/")
    data = None if body is None else json.dumps(body).encode("utf-8")
    for attempt in range(max(retries if method == "GET" else 1, CONNECT_RETRIES)):
        r = urllib.request.Request(url, data=data, method=method)
        r.add_header("Authorization", "Bearer " + token())
        r.add_header("Accept", "application/json")
        r.add_header("OData-MaxVersion", "4.0")
        r.add_header("OData-Version", "4.0")
        if data is not None:
            r.add_header("Content-Type", "application/json; charset=utf-8")
        if solution:
            r.add_header("MSCRM.SolutionUniqueName", solution)
        for k, v in (headers or {}).items():
            r.add_header(k, v)
        try:
            with urllib.request.urlopen(r, timeout=180) as resp:
                txt = resp.read().decode("utf-8", "replace")
                return resp.status, (json.loads(txt) if txt.strip().startswith(("{", "[")) else txt), dict(resp.headers)
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", "replace")
            try:
                txt = json.loads(txt)
            except ValueError:
                pass
            return e.code, txt, dict(e.headers)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            # a write repeats only when the connection was never made (WinError 10060/10061, name lookup): nothing reached the server
            never_sent = any(x in str(e) for x in ("10060", "10061", "getaddrinfo", "Name or service not known"))
            if method != "GET" and never_sent and attempt + 1 < CONNECT_RETRIES:
                log("RECONNECT %s %s (attempt %d): %s" % (method, url[-80:], attempt + 1, str(e)[:120]))
                time.sleep(min(60, 5 * (attempt + 1)))
                continue
            if attempt + 1 >= (retries if method == "GET" else 1):
                raise
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("unreachable")


def ok(st, body, what):
    if st >= 400:
        msg = body.get("error", {}).get("message", body) if isinstance(body, dict) else body
        raise RuntimeError("%s failed HTTP %s: %s" % (what, st, str(msg)[:600]))
    return body


def q(s):
    return urllib.parse.quote(s, safe="")


def get_all(entityset, select=None, flt=None, top=None):
    p = []
    if select:
        p.append("$select=" + select)
    if flt:
        p.append("$filter=" + q(flt))
    if top:
        p.append("$top=%d" % top)
    st, b, _ = req("GET", entityset + ("?" + "&".join(p) if p else ""))
    return ok(st, b, "GET " + entityset).get("value", [])


def first(entityset, flt, select=None):
    v = get_all(entityset, select, flt, 1)
    return v[0] if v else None


def label(text):
    return {"@odata.type": "Microsoft.Dynamics.CRM.Label",
            "LocalizedLabels": [{"@odata.type": "Microsoft.Dynamics.CRM.LocalizedLabel", "Label": text, "LanguageCode": LCID}]}


def entity_id_from(headers):
    loc = headers.get("OData-EntityId") or headers.get("odata-entityid") or ""
    return loc[loc.rfind("(") + 1:loc.rfind(")")] if "(" in loc else None


# ------------------------------------------------------------------ solution layer
def ensure_publisher(unique, friendly, prefix, optprefix):
    row = first("publishers", "uniquename eq '%s'" % unique, "publisherid,customizationprefix")
    if row:
        log("[have] publisher %s prefix %s" % (unique, row["customizationprefix"]))
        return row["publisherid"]
    st, b, h = req("POST", "publishers", {"uniquename": unique, "friendlyname": friendly, "customizationprefix": prefix,
                                          "customizationoptionvalueprefix": optprefix,
                                          "description": "Sarang Riang Early Years (fictional); synthetic demo data."})
    ok(st, b, "create publisher " + unique)
    log("[made] publisher %s prefix %s" % (unique, prefix))
    return entity_id_from(h)


def ensure_solution(unique, friendly, publisherid, description):
    row = first("solutions", "uniquename eq '%s'" % unique, "solutionid,version")
    if row:
        log("[have] solution %s %s" % (unique, row["version"]))
        return row["solutionid"]
    st, b, h = req("POST", "solutions", {"uniquename": unique, "friendlyname": friendly, "version": "1.0.0.0",
                                         "description": description, "publisherid@odata.bind": "/publishers(%s)" % publisherid})
    ok(st, b, "create solution " + unique)
    log("[made] solution %s" % unique)
    return entity_id_from(h)


# ------------------------------------------------------------------ tables and columns
def table_exists(logical):
    st, b, _ = req("GET", "EntityDefinitions(LogicalName='%s')?$select=LogicalName,EntitySetName,MetadataId" % logical)
    return b if st == 200 else None


def string_attr(schema, text, maxlen=100, primary=False, required=False):
    a = {"@odata.type": "Microsoft.Dynamics.CRM.StringAttributeMetadata", "SchemaName": schema, "MaxLength": maxlen,
         "FormatName": {"Value": "Text"}, "DisplayName": label(text), "Description": label(text),
         "RequiredLevel": {"Value": "ApplicationRequired" if required or primary else "None", "CanBeChanged": True,
                           "ManagedPropertyLogicalName": "canmodifyrequirementlevelsettings"}}
    if primary:
        a["IsPrimaryName"] = True
    return a


def decimal_attr(schema, text, precision=2, lo=-1e11, hi=1e11):
    return {"@odata.type": "Microsoft.Dynamics.CRM.DecimalAttributeMetadata", "SchemaName": schema, "Precision": precision,
            "MinValue": lo, "MaxValue": hi, "DisplayName": label(text), "Description": label(text),
            "RequiredLevel": {"Value": "None", "CanBeChanged": True, "ManagedPropertyLogicalName": "canmodifyrequirementlevelsettings"}}


def date_attr(schema, text):
    return {"@odata.type": "Microsoft.Dynamics.CRM.DateTimeAttributeMetadata", "SchemaName": schema, "Format": "DateOnly",
            "DateTimeBehavior": {"Value": "DateOnly"}, "DisplayName": label(text), "Description": label(text),
            "RequiredLevel": {"Value": "None", "CanBeChanged": True, "ManagedPropertyLogicalName": "canmodifyrequirementlevelsettings"}}


def ensure_table(schema, text, plural, primary_schema, primary_text, description, solution, primary_len=100):
    logical = schema.lower()
    have = table_exists(logical)
    if have:
        log("[have] table %s (set %s)" % (logical, have.get("EntitySetName")))
        return have
    body = {"@odata.type": "Microsoft.Dynamics.CRM.EntityMetadata", "SchemaName": schema, "DisplayName": label(text),
            "DisplayCollectionName": label(plural), "Description": label(description), "OwnershipType": "UserOwned",
            "IsActivity": False, "HasActivities": False, "HasNotes": False,
            "Attributes": [string_attr(primary_schema, primary_text, primary_len, primary=True)]}
    st, b, _ = req("POST", "EntityDefinitions", body, solution=solution)
    ok(st, b, "create table " + schema)
    log("[made] table %s" % logical)
    return table_exists(logical)


def ensure_column(table_logical, attr, solution):
    logical = attr["SchemaName"].lower()
    st, b, _ = req("GET", "EntityDefinitions(LogicalName='%s')/Attributes(LogicalName='%s')?$select=LogicalName" % (table_logical, logical))
    if st == 200:
        log("[have] column %s.%s" % (table_logical, logical))
        return
    st, b, _ = req("POST", "EntityDefinitions(LogicalName='%s')/Attributes" % table_logical, attr, solution=solution)
    ok(st, b, "create column %s.%s" % (table_logical, logical))
    log("[made] column %s.%s" % (table_logical, logical))


def ensure_key(table_logical, schema, text, attrs, solution):
    st, b, _ = req("GET", "EntityDefinitions(LogicalName='%s')/Keys?$select=LogicalName,EntityKeyIndexStatus" % table_logical)
    for k in ok(st, b, "keys").get("value", []):
        if k["LogicalName"] == schema.lower():
            log("[have] key %s (%s)" % (schema, k.get("EntityKeyIndexStatus")))
            return
    st, b, _ = req("POST", "EntityDefinitions(LogicalName='%s')/Keys" % table_logical,
                   {"SchemaName": schema, "DisplayName": label(text), "KeyAttributes": attrs}, solution=solution)
    ok(st, b, "create key " + schema)
    log("[made] key %s on %s" % (schema, ",".join(attrs)))


def nav(entity, referenced):
    """Single-valued navigation property names on `entity` that point at `referenced` (from metadata)."""
    st, b, _ = req("GET", "EntityDefinitions(LogicalName='%s')/ManyToOneRelationships"
                          "?$select=ReferencingAttribute,ReferencedEntity,ReferencingEntityNavigationPropertyName" % entity)
    return [(r["ReferencingAttribute"], r["ReferencingEntityNavigationPropertyName"])
            for r in ok(st, b, "nav " + entity).get("value", []) if r["ReferencedEntity"] == referenced]


def add_component(solution, component_id, component_type):
    st, b, _ = req("POST", "AddSolutionComponent", {"ComponentId": component_id, "ComponentType": component_type,
                                                   "SolutionUniqueName": solution, "AddRequiredComponents": False,
                                                   "DoNotIncludeSubcomponents": False})
    ok(st, b, "AddSolutionComponent %s type %s" % (component_id, component_type))


def publish_all():
    st, b, _ = req("POST", "PublishAllXml", {})
    ok(st, b, "PublishAllXml")
    log("[done] PublishAllXml")


def dump(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
