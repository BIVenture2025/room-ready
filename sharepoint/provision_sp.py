#!/usr/bin/env python3
"""create the lists of schema.json on the site, load the sample data, read every list back and compare each value.
Usage (Windows, m365 signed in): provision_sp.py <site url> [--load] [--only L1,L2]. A list that already holds rows is never loaded again."""
import csv, datetime as dt, json, os, subprocess, sys, tempfile, urllib.parse
H = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(H, "..", "data", "out"); SCH = json.load(open(os.path.join(H, "schema.json"), encoding="utf-8"))
SITE = sys.argv[1].rstrip("/"); ONLY = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None; NOW = 0x08000000
q = lambda s: '"' + str(s).replace('"', '\\"') + '"'
def m(*a, check=True):
    p = subprocess.run("m365 " + " ".join(a), shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NOW)
    if check and p.returncode: raise RuntimeError(" ".join(a)[:200] + " | " + p.stderr[-500:])
    return p.stdout
js = lambda *a: json.loads(m(*a, "--output json") or "[]")
XML = {"DateOnly": "Type='DateTime' Format='DateOnly'", "DateTime": "Type='DateTime' Format='DateTime'", "Number": "Type='Number'", "Note": "Type='Note' NumLines='6' RichText='FALSE'", "Text": "Type='Text' MaxLength='255'"}
def rows(name, L, me):
    if L["source"] is None: return []
    if L["source"] == "settings": return [dict(Title=k, SettingValue=v, Unit=u, Meaning=t) for k, v, u, t in SCH["settings"]]
    if L["source"] == "staff":
        F = list(csv.DictReader(open(os.path.join(DATA, "faults.csv"), encoding="utf-8"))); B = list(csv.DictReader(open(os.path.join(DATA, "blocks.csv"), encoding="utf-8")))
        n = {(f["ReportedBy"], "Room Attendant") for f in F} | {(f["Technician"], "Technician") for f in F} | {(f["ReleasedBy"], "Supervisor") for f in F} | {(b["SetBy"], "Duty Manager") for b in B}
        return [dict(Title=a, Hotel=a[:2], StaffRole=r, Email="", Tester="No") for a, r in sorted(n) if a] + [dict(Title="Chief Engineer", Hotel="", StaffRole="Chief Engineer", Email=me, Tester="Yes")]
    out = []; rn = L.get("rename", {})
    for r in csv.DictReader(open(os.path.join(DATA, L["source"]), encoding="utf-8")):
        x = {rn.get(k, k): v for k, v in r.items()}; x["Title"] = x.pop(L["title"])
        if name == "RR_Blocks": x["IsOpen"] = "No" if x["ReturnedAt"] else "Yes"; x["Review"] = "No"
        if name == "RR_Hotels": x["TechnicianMail"] = x["ManagerMail"] = me
        out.append(x)
    return out
def main():
    me = json.loads(m("status", "--output json"))["connectedAs"]; res = {}; tmp = tempfile.mkdtemp(); have = {l["Title"] for l in js("spo list list", "--webUrl", q(SITE), "--properties Title")}
    for name, L in SCH["lists"].items():
        if ONLY and name not in ONLY: continue
        if name not in have: m("spo list add", "--webUrl", q(SITE), "--title", q(name), "--baseTemplate GenericList")
        there = {f["InternalName"] for f in js("spo field list", "--webUrl", q(SITE), "--listTitle", q(name), "--query", q("[].{InternalName:InternalName}"))}
        for c, k in L["columns"].items():
            if c not in there: m("spo field add", "--webUrl", q(SITE), "--listTitle", q(name), "--xml", q(f"<Field {XML[k]} DisplayName='{c}' Name='{c}' StaticName='{c}'/>"))
        for c in L["index"]: m("spo field set", "--webUrl", q(SITE), "--listTitle", q(name), "--internalName", q(c), "--Indexed true")
        cnt = lambda: int(js("spo list get", "--webUrl", q(SITE), "--title", q(name), "--properties ItemCount")["ItemCount"])
        want = rows(name, L, me); n0 = cnt()
        if "--load" in sys.argv and want and n0 == 0:
            f = os.path.join(tmp, name + ".csv"); cols = ["Title"] + [c for c in L["columns"] if any(str(r.get(c, "")) for r in want)]
            with open(f, "w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh); w.writerow(cols)
                for r in want: w.writerow([(str(r.get(c, "")) + {"DateOnly": " 12:00:00", "DateTime": ":00"}.get(L["columns"].get(c), "")) if str(r.get(c, "")) else "" for c in cols])
            m("spo listitem batch add", "--webUrl", q(SITE), "--listTitle", q(name), "--filePath", q(f))
        got = js("spo listitem list", "--webUrl", q(SITE), "--listTitle", q(name), "--fields", q(",".join(["Id", "Title"] + list(L["columns"])))); by = {g["Title"]: g for g in got}; bad = []; cells = 0
        for r in want:
            g = by.get(r["Title"]) 
            if g is None: bad.append((r["Title"], "missing")); continue
            for c, k in L["columns"].items():
                a, b = str(r.get(c, "") or ""), g.get(c); cells += 1
                if k == "Number": ok = (a == "" and b is None) or (a != "" and b is not None and float(a) == float(b))
                elif k in ("DateOnly", "DateTime"):
                    loc = (dt.datetime.fromisoformat(b.replace("Z", "+00:00")).replace(tzinfo=None) + dt.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M") if b else ""
                    ok = (a == loc) if k == "DateTime" else (a == loc[:10])
                else: ok = a == (b or "")
                if not ok and len(bad) < 5: bad.append((r["Title"], c, a, b))
        res[name] = dict(was=n0, source=len(want), items=len(got), unique=len(by), cells_compared=cells, different=bad); print(name, res[name], flush=True)
    if not ONLY or "files" in ONLY:
        lib = SCH["library"]; rel = urllib.parse.urlparse(SITE).path + "/" + lib["name"]
        for f in lib["files"]: m("spo file add", "--webUrl", q(SITE), "--folder", q(rel), "--path", q(os.path.join(DATA, f)), "--overwrite", "true")
        got = {x["Name"]: int(x["Length"]) for x in js("spo file list", "--webUrl", q(SITE), "--folderUrl", q(rel))}; res["files"] = {f: (os.path.getsize(os.path.join(DATA, f)), got.get(f)) for f in lib["files"]}; print("files", res["files"])
    json.dump(res, open(os.path.join(H, "provision_result.json"), "w"), indent=1)
main()
