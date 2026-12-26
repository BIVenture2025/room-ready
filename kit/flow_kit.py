#!/usr/bin/env python3
"""flow_kit.py - build Power Automate solution-flow definitions in Python, and lint them before activation.

WHY (guide §180, §182, §183, §185). A solution flow is a Dataverse `workflow` row whose `clientdata` is this JSON;
activation validates ONE error at a time (§180b), so every shape we already paid to learn is checked here first.
P33's gen_flows.py held its own `http()`/`definition()` helpers; this is the shared version, extended with the
patterns read from 55 solution-flow definitions in the PnP repos (FLOW_CONNECTOR_COOKBOOK.json, 2026-11-10).

BUILD
    from flow_kit import *
    t = trigger_powerapp_v2([("FileName", "string"), ("Round", "number")])
    body = try_catch_respond([compose("Echo", "@triggerBody()?['text']")], ok={"status": "ok"})
    d = definition(t, body, params=["SiteUrl (cfpa_SiteUrl)"], conns=["shared_sharepointonline"], prefix="cfpa")
    lint_flow(d)        # -> list of findings; [] means activation has nothing we know to refuse
CLI
    python3 flow_kit.py lint <workflow.json | clientdata.json | folder> [--json]   exit 0 / 1 errors / 4 read nothing
    python3 flow_kit.py --selftest
"""
from __future__ import annotations

import json
import os
import re
import sys

SCHEMA = "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#"
SP = "shared_sharepointonline"
ODATA = {"Accept": "application/json;odata=nometadata", "Content-Type": "application/json;odata=nometadata"}


# ============================================================================ triggers
def trigger_powerapp_v2(inputs: list) -> dict:
    """The ONLY kind Studio's 'Add a flow' lists. inputs: [(name, 'string'|'number'|'boolean'|'file')].
    Power Fx call: '<Flow API name>'.Run(arg1, arg2, ...) in this order. The 'file' kind ({contentBytes, name}) is from
    knowledge and NOT proven here. The PROVEN way to send a picked file (P33 S4 (para 185a)): a 'string' input that
    receives a data URI from ModernAttachments (typed Items + JSON(..., IncludeBinaryData)); the flow takes the part
    after the last comma (base64ToBinary)."""
    props, req = {}, []
    hint = {"string": "TEXT", "number": "NUMBER", "boolean": "BOOLEAN"}
    for name, kind in inputs:
        if kind == "file":
            props[name] = {"title": name, "type": "object", "x-ms-dynamically-added": True, "description": "Please select file or image",
                           "x-ms-content-hint": "FILE", "properties": {"name": {"type": "string"}, "contentBytes": {"type": "string", "format": "byte"}}}
        else:
            props[name] = {"title": name, "type": kind, "x-ms-dynamically-added": True, "description": f"Please enter {name}",
                           "x-ms-content-hint": hint[kind]}
        req.append(name)
    return {"manual": {"type": "Request", "kind": "PowerAppV2", "inputs": {"schema": {"type": "object", "properties": props, "required": req}}}}


def trigger_button() -> dict:
    """Run-panel trigger: fine for setup/admin flows, INVISIBLE to Studio."""
    return {"manual": {"type": "Request", "kind": "Button", "inputs": {"schema": {"type": "object", "properties": {}, "required": []}}}}


def trigger_recurrence(frequency="Day", interval=1, hours=None, tz="Singapore Standard Time") -> dict:
    """Malaysia has no named Windows zone of its own; 'Singapore Standard Time' is UTC+8 with no DST."""
    rec = {"frequency": frequency, "interval": interval, "timeZone": tz}
    if hours is not None:
        rec["schedule"] = {"hours": [str(h) for h in hours]}
    return {"Recurrence": {"type": "Recurrence", "recurrence": rec}}


def trigger_sp_item_created(site_param: str, list_param: str) -> dict:
    """POLLING trigger: OpenApiConnection + recurrence + splitOn, operationId GetOnNewItems.
    It watermarks at activation: items created before it is on are never seen."""
    return {"When_an_item_is_created": {"type": "OpenApiConnection", "recurrence": {"interval": 1, "frequency": "Minute"},
            "splitOn": "@triggerOutputs()?['body/value']",
            "inputs": {"host": {"apiId": f"/providers/Microsoft.PowerApps/apis/{SP}", "connectionName": SP, "operationId": "GetOnNewItems"},
                       "parameters": {"dataset": f"@parameters('{site_param}')", "table": f"@parameters('{list_param}')"},
                       "authentication": "@parameters('$authentication')"}}}


SKIP_CREATES = "@not(equals(triggerBody()?['{VersionNumber}'],'1.0'))"   # trigger condition: modified only


def trigger_sp_item_modified(site_param: str, list_param: str, conditions=()) -> dict:
    """POLLING created-or-modified trigger (GetOnUpdatedItems) with trigger conditions, the shape the
    column-change sample saves (Power App Sample FA04). Conditions are evaluated before a run
    starts, so a filtered-out change costs no run: SKIP_CREATES drops new items; add
    "@equals(triggerBody()?['Status/Value'],'In repair')" to pre-filter on the new value."""
    t = {"type": "OpenApiConnection", "recurrence": {"interval": 1, "frequency": "Minute"},
         "splitOn": "@triggerOutputs()?['body/value']",
         "inputs": {"host": {"apiId": f"/providers/Microsoft.PowerApps/apis/{SP}", "connectionName": SP, "operationId": "GetOnUpdatedItems"},
                    "parameters": {"dataset": f"@parameters('{site_param}')", "table": f"@parameters('{list_param}')"},
                    "authentication": "@parameters('$authentication')"}}
    if conditions:
        t["conditions"] = [{"expression": c} for c in conditions]
    return {"When_an_item_is_created_or_modified": t}


# ============================================================================ actions
def _after(prev):
    if prev is None:
        return {}
    if isinstance(prev, dict):
        return prev
    return {prev: ["Succeeded"]}


def compose(name, value, after=None):
    return name, {"runAfter": _after(after), "type": "Compose", "inputs": value}


def sp_http(name, site_param, method, uri, body=None, headers=None, after=None):
    """SharePoint 'Send an HTTP request' - the Swiss-army action (30 of 131 connector calls in the PnP corpus)."""
    p = {"dataset": f"@parameters('{site_param}')", "parameters/method": method, "parameters/uri": uri,
         "parameters/headers": dict(ODATA, **(headers or {}))}
    if body is not None:
        p["parameters/body"] = body
    return name, {"runAfter": _after(after), "type": "OpenApiConnection",
                  "inputs": {"host": {"apiId": f"/providers/Microsoft.PowerApps/apis/{SP}", "connectionName": SP, "operationId": "HttpRequest"},
                             "parameters": p, "authentication": "@parameters('$authentication')"}}


def sp_merge_item(name, site_param, list_guid_expr, item_id_expr, fields: dict, after=None):
    """Partial update: PatchItem demands EVERY required column; MERGE sends only the changed ones."""
    return sp_http(name, site_param, "POST", f"_api/web/lists(guid'{list_guid_expr}')/items({item_id_expr})",
                   body=fields, headers={"X-HTTP-Method": "MERGE", "IF-MATCH": "*"}, after=after)


def sp_create_file(name, site_param, folder_path, file_name, content, after=None):
    """Cookbook shape (4 uses): dataset/folderPath/name/body, chunked transfer."""
    return name, {"runAfter": _after(after), "type": "OpenApiConnection", "runtimeConfiguration": {"contentTransfer": {"transferMode": "Chunked"}},
                  "inputs": {"host": {"apiId": f"/providers/Microsoft.PowerApps/apis/{SP}", "connectionName": SP, "operationId": "CreateFile"},
                             "parameters": {"dataset": f"@parameters('{site_param}')", "folderPath": folder_path, "name": file_name, "body": content},
                             "authentication": "@parameters('$authentication')"}}


def send_email_v2(name, to, subject, html_body, after=None, importance="Normal"):
    """Office 365 Outlook SendEmailV2 (10 uses in the corpus): emailMessage/To|Subject|Body|Importance."""
    return name, {"runAfter": _after(after), "type": "OpenApiConnection",
                  "inputs": {"host": {"apiId": "/providers/Microsoft.PowerApps/apis/shared_office365", "connectionName": "shared_office365",
                                      "operationId": "SendEmailV2"},
                             "parameters": {"emailMessage/To": to, "emailMessage/Subject": subject, "emailMessage/Body": html_body,
                                            "emailMessage/Importance": importance},
                             "authentication": "@parameters('$authentication')"}}


def sp_get_item_changes(name, site_param, list_param, after=None):
    """'Get changes for an item or a file (properties only)' since the trigger window opened. Read one column with
    @outputs('<name>')?['body/ColumnHasChanged/<InternalName>'] (FA04). Only meaningful under a polling SP trigger."""
    return name, {"runAfter": _after(after), "type": "OpenApiConnection",
                  "inputs": {"host": {"apiId": f"/providers/Microsoft.PowerApps/apis/{SP}", "connectionName": SP, "operationId": "GetItemChanges"},
                             "parameters": {"dataset": f"@parameters('{site_param}')", "table": f"@parameters('{list_param}')",
                                            "id": "@triggerBody()?['ID']", "since": "@triggerBody()?['{TriggerWindowStartToken}']",
                                            "includeDrafts": False},
                             "authentication": "@parameters('$authentication')"}}


def if_column_changed(name, changes_action, column, then_actions: list, after=None):
    """Run then_actions only when <column> (internal name) changed in this edit (pairs with sp_get_item_changes)."""
    return name, {"runAfter": _after(after), "type": "If",
                  "expression": {"and": [{"equals": [f"@outputs('{changes_action}')?['body/ColumnHasChanged/{column}']", "@true"]}]},
                  "actions": dict(then_actions), "else": {"actions": {}}}


def start_and_wait_approval(name, title, assigned_to, details="", approval_type="Basic", after=None):
    """Approvals 'Start and wait for an approval' (webhook; the run waits). Seen in 4 of the 7 sample flows (FA01, FA02,
    CO02, AG01). assigned_to is a ';'-separated e-mail string; read the result with body('<name>')?['outcome']."""
    return name, {"runAfter": _after(after), "type": "OpenApiConnectionWebhook",
                  "inputs": {"host": {"apiId": "/providers/Microsoft.PowerApps/apis/shared_approvals", "connectionName": "shared_approvals",
                                      "operationId": "StartAndWaitForAnApproval"},
                             "parameters": {"approvalType": approval_type, "WebhookApprovalCreationInput/title": title,
                                            "WebhookApprovalCreationInput/assignedTo": assigned_to,
                                            "WebhookApprovalCreationInput/details": details},
                             "authentication": "@parameters('$authentication')"}}


def child_flow(name, workflow_id, body: dict, after=None):
    """Run a child flow (corpus shape): host.workflowReferenceName = the child's workflowid, lower case.
    The child needs a manual/PowerApps trigger and a Response, and 'run-only users' set to a connection."""
    return name, {"runAfter": _after(after), "type": "Workflow", "inputs": {"host": {"workflowReferenceName": workflow_id.lower()}, "body": body}}


def scope(name, actions: list, after=None):
    return name, {"runAfter": _after(after), "type": "Scope", "actions": dict(actions)}


def respond_powerapp(name, body: dict, after=None):
    props = {k: {"title": k, "x-ms-dynamically-added": True, "type": "string"} for k in body}
    return name, {"runAfter": _after(after), "type": "Response", "kind": "PowerApp",
                  "inputs": {"statusCode": 200, "body": body, "schema": {"type": "object", "properties": props}}}


def chain(*steps):
    """Wire steps one after another (each runs after the previous Succeeded). Returns [(name, action), ...]."""
    out, prev = [], None
    for n, a in steps:
        if prev is not None and not a["runAfter"]:
            a["runAfter"] = {prev: ["Succeeded"]}
        out.append((n, a)); prev = n
    return out


def try_catch_respond(try_actions: list, ok: dict, trigger="PowerApp"):
    """ALWAYS REPLY (PnP always-reply-to-request, read 2026-11-10): one Try scope; the OK response after it succeeds;
    the error response after it Failed/TimedOut/Skipped, carrying the first failed action's message; then Terminate
    Failed so run history shows the failure (a flow that 'succeeds' on a blocked run hides it - P24 lesson).
    The app always gets a record back: {status, message, ...ok}. Response bodies are text: the app reads strings."""
    err_body = {k: "" for k in ok}; err_body.update({"status": "error", "message": "@{first(body('Errors'))?['error']?['message']}"})
    ok_body = dict(ok); ok_body.setdefault("status", "ok"); ok_body.setdefault("message", "")
    resp = respond_powerapp if trigger == "PowerApp" else None
    acts = [scope("Try", chain(*try_actions)),
            resp("Respond_OK", ok_body, after={"Try": ["Succeeded"]}),
            ("Errors", {"runAfter": {"Try": ["Failed", "TimedOut", "Skipped"]}, "type": "Query",
                        "inputs": {"from": "@result('Try')", "where": "@equals(item()?['status'], 'Failed')"}}),
            resp("Respond_Error", err_body, after="Errors"),
            ("Terminate_Failed", {"runAfter": {"Respond_Error": ["Succeeded"]}, "type": "Terminate",
                                  "inputs": {"runStatus": "Failed", "runError": {"code": "TryFailed", "message": "@{first(body('Errors'))?['error']?['message']}"}}})]
    return acts


def definition(triggers: dict, actions: list, params: list = (), conns: list = (SP,), prefix="new"):
    """The `clientdata` body. params are env-var display names 'Display (schema)'."""
    p = {"$connections": {"defaultValue": {}, "type": "Object"}, "$authentication": {"defaultValue": {}, "type": "SecureObject"}}
    for name in params:
        m = re.match(r".*\((\w+)\)$", name)
        p[name] = {"defaultValue": "", "type": "String", "metadata": {"schemaName": m.group(1) if m else name}}
    cr = {c: {"runtimeSource": "embedded", "connection": {"connectionReferenceLogicalName": f"{prefix}_{c.replace('shared_', '')}"},
              "api": {"name": c}} for c in conns}
    return {"properties": {"connectionReferences": cr, "definition": {"$schema": SCHEMA, "contentVersion": "1.0.0.0", "parameters": p,
            "triggers": triggers, "actions": dict(actions), "outputs": {}}}, "schemaVersion": "1.0.0.0"}


# ============================================================================ lint
URL = re.compile(r"https://[A-Za-z0-9-]+\.sharepoint\.com", re.I)


def _all_actions(actions: dict, path=""):
    for name, a in (actions or {}).items():
        yield name, a, path, actions
        yield from _all_actions(a.get("actions"), f"{path}{name}/")
        if isinstance(a.get("else"), dict):
            yield from _all_actions(a["else"].get("actions"), f"{path}{name}/else/")
        for cn, c in (a.get("cases") or {}).items():
            yield from _all_actions(c.get("actions"), f"{path}{name}/{cn}/")
        if isinstance(a.get("default"), dict):
            yield from _all_actions(a["default"].get("actions"), f"{path}{name}/default/")


def lint_flow(doc: dict) -> list:
    F = []
    props = doc.get("properties", doc)
    d = props.get("definition") or {}
    crefs = set((props.get("connectionReferences") or {}).keys())
    trig = d.get("triggers") or {}
    seen = {}
    for name, a, path, siblings in _all_actions(d.get("actions")):
        seen.setdefault(name, []).append(path)
        for dep in (a.get("runAfter") or {}):
            if dep not in siblings:
                F.append(("error", "RUNAFTER_TARGET", path + name, f"runAfter {dep!r} is not a sibling in the same scope"))
        inp = a.get("inputs") if isinstance(a.get("inputs"), dict) else {}
        host = inp.get("host") or {}
        if a.get("type") in ("OpenApiConnection", "OpenApiConnectionWebhook"):
            cn = host.get("connectionName") or (host.get("apiId") or "").split("/")[-1]
            if crefs and cn and cn not in crefs:
                F.append(("error", "CONNECTION_REF_MISSING", path + name, f"connector {cn} has no entry in connectionReferences"))
            op = host.get("operationId")
            if op == "PatchItem":
                F.append(("warn", "SP_PATCHITEM", path + name, "PatchItem demands every required column; use HttpRequest MERGE for a partial update"))
            if op == "RunScriptProdV2" and "ScriptParameters" not in json.dumps(inp.get("parameters", {})):
                F.append(("error", "SCRIPT_PARAMETERS", path + name, "RunScriptProdV2 needs \"ScriptParameters\": {}"))
            if "approval" in (host.get("apiId") or "").lower():
                for k in (inp.get("parameters") or {}):
                    if k.startswith("ApprovalCreationInput/"):
                        F.append(("error", "APPROVAL_PARAM", path + name, "Approvals parameters are WebhookApprovalCreationInput/..."))
                        break
        blob = json.dumps(inp)
        if URL.search(blob):
            F.append(("warn", "HARDCODED_TENANT_URL", path + name, "a tenant URL in an action breaks export/import: use a site environment variable"))
    for n, paths in seen.items():
        if len(paths) > 1:
            F.append(("error", "DUP_ACTION_NAME", n, f"action name used {len(paths)} times; names are unique across the WHOLE flow"))
    for tn, t in trig.items():
        kind = t.get("kind"); op = ((t.get("inputs") or {}).get("host") or {}).get("operationId")
        if t.get("type") == "Request" and kind == "PowerApp":
            F.append(("warn", "POWERAPP_V1_TRIGGER", tn, "kind PowerApp (v1); new flows use PowerAppV2, the kind Studio lists"))
        if t.get("type") == "Request" and kind == "Button":
            F.append(("info", "BUTTON_TRIGGER", tn, "Button kind is invisible to Studio's 'Add a flow'"))
        if op == "GetOnNewItems" and (t.get("type") != "OpenApiConnection" or "recurrence" not in t):
            F.append(("error", "SP_TRIGGER_SHAPE", tn, "GetOnNewItems is a POLLING trigger: OpenApiConnection + recurrence"))
        if op == "OnNewItem":
            F.append(("error", "SP_TRIGGER_OP", tn, "OnNewItem is not an operation; it is GetOnNewItems"))
        if t.get("type") == "Request" and kind in ("PowerApp", "PowerAppV2"):
            acts = list(_all_actions(d.get("actions")))
            responses = [a for _, a, _, _ in acts if a.get("type") == "Response"]
            if not responses:
                # WARN, not error: 3 of 12 app-triggered flows in the PnP corpus are fire-and-forget by design
                # (false-positive control, 2026-11-10). Wrong only when the app reads a result.
                F.append(("warn", "NO_RESPONSE", tn, "no Respond to a PowerApp: fine for fire-and-forget, wrong if the app reads .Run()'s result"))
            else:
                covers_fail = any(set(st) & {"Failed", "TimedOut"} for _, a, _, _ in acts
                                  for st in (a.get("runAfter") or {}).values() if a.get("type") in ("Response", "Query"))
                if not covers_fail:
                    F.append(("warn", "NO_ERROR_RESPONSE", tn, "no response runs after a failure: the app waits, then errors (use try_catch_respond)"))
        if URL.search(json.dumps(t)):
            F.append(("warn", "HARDCODED_TENANT_URL", tn, "a tenant URL in the trigger: use a site environment variable"))
    for pn, pv in (d.get("parameters") or {}).items():
        if isinstance(pv, dict) and URL.search(str(pv.get("defaultValue", ""))):
            F.append(("warn", "PARAM_DEFAULT_URL", pn, "parameter default carries a tenant URL (ships in the export; PnP upload-to-sharepoint does this)"))
    return F


def _load(path):
    d = json.load(open(path, encoding="utf-8-sig"))
    if isinstance(d, dict) and isinstance(d.get("clientdata"), str):   # a Dataverse workflow row
        d = json.loads(d["clientdata"])
    return d


def lint_cli(argv):
    as_json = "--json" in argv
    paths = [a for a in argv if not a.startswith("--")]
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += [os.path.join(dp, f) for dp, _, fn in os.walk(p) for f in fn if f.endswith(".json")]
        elif os.path.isfile(p):
            files.append(p)
    out, read = {}, 0
    for f in sorted(files):
        try:
            d = _load(f)
        except Exception:
            continue
        if not isinstance(d, dict) or "definition" not in d.get("properties", d):
            continue
        read += 1
        out[f] = lint_flow(d)
    errs = sum(1 for fs in out.values() for x in fs if x[0] == "error")
    warns = sum(1 for fs in out.values() for x in fs if x[0] == "warn")
    if as_json:
        print(json.dumps({k: [dict(zip(("severity", "rule", "where", "message"), x)) for x in v] for k, v in out.items()}, indent=1))
    else:
        for f, fs in out.items():
            for s, r, w, m in fs:
                print(f"  {s.upper():5s} {r:22s} {os.path.basename(f)}:{w}  {m}")
    print(f"[scan] {read} flow definition(s) read; {errs} error(s), {warns} warning(s)", file=sys.stderr if as_json else sys.stdout)
    return 4 if read == 0 else (1 if errs else 0)


# ============================================================================ selftest
def selftest():
    fails = 0
    def check(c, m):
        nonlocal fails
        print(("  ok   " if c else "  FAIL ") + m); fails += 0 if c else 1
    site = "SiteUrl (cfpa_SiteUrl)"
    body = try_catch_respond([compose("Echo", "@triggerBody()?['FileName']"),
                              sp_http("Read_list", site, "GET", "_api/web/lists/getbytitle('X')/items?$top=1")],
                             ok={"rows": "1"})
    d = definition(trigger_powerapp_v2([("FileName", "string"), ("Round", "number")]), body, params=[site], prefix="cfpa")
    f = lint_flow(d)
    check(not [x for x in f if x[0] in ("error", "warn")], f"positive: try_catch_respond flow lints clean ({f})")
    check(d["properties"]["definition"]["actions"]["Try"]["actions"]["Read_list"]["runAfter"] == {"Echo": ["Succeeded"]}, "chain wires runAfter")
    check(json.loads(json.dumps(d)) == d, "definition is plain JSON (round-trips)")
    neg = []
    d2 = json.loads(json.dumps(d)); d2["properties"]["definition"]["actions"]["Try"]["actions"]["Respond_OK"] = {"runAfter": {}, "type": "Compose", "inputs": 1}
    neg.append(("DUP_ACTION_NAME", d2))
    d3 = json.loads(json.dumps(d)); d3["properties"]["definition"]["actions"]["Try"]["actions"]["Echo"]["runAfter"] = {"Nope": ["Succeeded"]}
    neg.append(("RUNAFTER_TARGET", d3))
    d4 = json.loads(json.dumps(d)); d4["properties"]["connectionReferences"] = {"shared_office365": {}}
    neg.append(("CONNECTION_REF_MISSING", d4))
    d5 = definition(trigger_powerapp_v2([]), [compose("A", 1)]); neg.append(("NO_RESPONSE", d5))
    d6 = definition(trigger_powerapp_v2([]), [compose("A", 1), respond_powerapp("R", {"a": "1"}, after="A")]); neg.append(("NO_ERROR_RESPONSE", d6))
    t7 = trigger_sp_item_created(site, "L (cfpa_L)"); t7["When_an_item_is_created"].pop("recurrence"); neg.append(("SP_TRIGGER_SHAPE", definition(t7, [compose("A", 1)])))
    d8 = definition(trigger_button(), [sp_http("X", site, "GET", "https://contoso.sharepoint.com/sites/a/_api/web")]); neg.append(("HARDCODED_TENANT_URL", d8))
    d9 = definition(trigger_button(), [("Run_script", {"runAfter": {}, "type": "OpenApiConnection", "inputs": {"host": {
        "apiId": "/providers/Microsoft.PowerApps/apis/shared_excelonlinebusiness", "connectionName": "shared_excelonlinebusiness",
        "operationId": "RunScriptProdV2"}, "parameters": {"scriptId": "x"}}})], conns=[SP, "shared_excelonlinebusiness"])
    neg.append(("SCRIPT_PARAMETERS", d9))
    for rule, dd in neg:
        check(rule in [x[1] for x in lint_flow(dd)], f"negative: {rule} fires")
    check("BUTTON_TRIGGER" in [x[1] for x in lint_flow(d8)], "info: Button trigger is reported")
    # column-change pattern (Power App Sample FA04) + approval: must lint clean and carry the sample's shape
    lst = "List (cfpa_List)"
    dc = definition(trigger_sp_item_modified(site, lst, [SKIP_CREATES]),
                    chain(sp_get_item_changes("Changes", site, lst),
                          if_column_changed("If_Status_changed", "Changes", "Status",
                                            [start_and_wait_approval("Approve", "Review @{triggerBody()?['Title']}", "a@b.c")])),
                    params=[site, lst], conns=[SP, "shared_approvals"], prefix="cfpa")
    fc = lint_flow(dc)
    check(not [x for x in fc if x[0] == "error"], f"positive: column-change + approval flow lints without errors ({fc})")
    trg = dc["properties"]["definition"]["triggers"]["When_an_item_is_created_or_modified"]
    check(trg["inputs"]["host"]["operationId"] == "GetOnUpdatedItems" and trg["conditions"][0]["expression"] == SKIP_CREATES,
          "column-change trigger carries GetOnUpdatedItems + the skip-creates condition")
    print(f"selftest: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    if len(sys.argv) > 2 and sys.argv[1] == "lint":
        sys.exit(lint_cli(sys.argv[2:]))
    print(__doc__); sys.exit(2)
