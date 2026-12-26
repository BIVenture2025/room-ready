"""put the model and the report into your workspace (set W), refresh, and run DAX there. Windows, signed in with az.
deploy.py model | report | bind | refresh | dax <in.dax> <out.json> | state"""
import base64, json, os, subprocess, sys, time, urllib.error, urllib.request
W = "<your-workspace-id>"; H = os.path.dirname(os.path.abspath(__file__)); N = "P45_RoomReady"; ST = os.path.join(H, "deploy_state.json"); PB = "https://analysis.windows.net/powerbi/api"; FB = "https://api.fabric.microsoft.com"; _T = {}
def tok(r):
    if r not in _T: _T[r] = json.loads(subprocess.run(["az.cmd", "account", "get-access-token", "--resource", r, "-o", "json"], capture_output=True, text=True, creationflags=0x08000000, timeout=90).stdout)["accessToken"]
    return _T[r]
def call(m, u, b=None, r=FB):
    q = urllib.request.Request(u, method=m, data=None if b is None else json.dumps(b).encode()); q.add_header("Authorization", "Bearer " + tok(r)); q.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(q, timeout=170) as x: return x.status, dict(x.headers), x.read().decode("utf-8-sig")
    except urllib.error.HTTPError as e: return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
F = f"{FB}/v1/workspaces/{W}"; G = f"https://api.powerbi.com/v1.0/myorg/groups/{W}"
S = json.load(open(ST)) if os.path.exists(ST) else {}
def save(): json.dump(S, open(ST, "w"), indent=1)
def wait(s, h, b):
    print("http", s, b[:500])
    while s == 202 and h.get("Location"):
        time.sleep(4); s2, h2, b2 = call("GET", h["Location"]); x = json.loads(b2 or "{}").get("status"); print(" ", x)
        if x in ("Succeeded", "Failed") or s2 >= 400:
            if x != "Succeeded": print(b2[:1500]); sys.exit(1)
            return
    if s >= 400: sys.exit(1)
def parts(folder, over=None):
    o = []
    for r, _, fs in os.walk(folder):
        for f in fs:
            p = os.path.join(r, f); key = os.path.relpath(p, folder).replace(os.sep, "/")
            if key.startswith(".pbi"): continue
            raw = (over or {}).get(key) or open(p, "rb").read(); o.append({"path": key, "payload": base64.b64encode(raw).decode(), "payloadType": "InlineBase64"})
    return o
def put(kind, folder, key, over=None):
    ps = parts(folder, over); print(kind, len(ps), "parts"); ex = [x for x in json.loads(call("GET", f"{F}/{kind}")[2])["value"] if x["displayName"] == N]
    if ex: wait(*call("POST", f"{F}/{kind}/{ex[0]['id']}/updateDefinition", {"definition": {"parts": ps}}))
    else: wait(*call("POST", f"{F}/{kind}", {"displayName": N, "description": "Room Ready. Synthetic data, fictional hotel group.", "definition": {"parts": ps}}))
    S[key] = [x for x in json.loads(call("GET", f"{F}/{kind}")[2])["value"] if x["displayName"] == N][0]["id"]; save(); print(key, S[key])
a = sys.argv[1]
if a == "model": put("semanticModels", os.path.join(H, N + ".SemanticModel"), "model"); print(call("GET", f"{G}/datasets/{S['model']}/datasources", None, PB)[2][:700])
if a == "report":
    d = json.load(open(os.path.join(H, N + ".Report", "definition.pbir"), encoding="utf-8")); d["datasetReference"] = {"byConnection": {"connectionString": "semanticmodelid=" + S["model"]}}
    put("reports", os.path.join(H, N + ".Report"), "report", {"definition.pbir": json.dumps(d).encode()}); print(call("GET", f"{G}/reports/{S['report']}", None, PB)[2][:600])
if a == "refresh":
    s, h, b = call("POST", f"{G}/datasets/{S['model']}/refreshes", {"notifyOption": "NoNotification"}, PB); print("refresh", s, b[:400])
    if s >= 400: sys.exit(1)
    for _ in range(70):
        time.sleep(6); r = json.loads(call("GET", f"{G}/datasets/{S['model']}/refreshes?$top=1", None, PB)[2])["value"]
        if r and r[0]["status"] != "Unknown": print(json.dumps(r[0])[:1500]); sys.exit(0 if r[0]["status"] == "Completed" else 1)
if a == "dax":
    E = os.getcwd(); s, h, b = call("POST", f"{G}/datasets/{S['model']}/executeQueries", {"queries": [{"query": open(os.path.join(E, sys.argv[2]), encoding="utf-8").read()}], "serializerSettings": {"includeNulls": True}}, PB); print("http", s, b[:300] if s >= 400 else "")
    if s >= 400: sys.exit(1)
    rows = json.loads(b)["results"][0]["tables"][0]["rows"]; json.dump(rows, open(os.path.join(E, sys.argv[3]), "w"), indent=1); print("rows", len(rows)); print(json.dumps(rows[0])[:600] if len(rows) == 1 else "")
