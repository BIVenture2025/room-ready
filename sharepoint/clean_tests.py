"""put the lists back to the sample data. Test rows (not in the source files) go to the site's recycle bin; a changed sample row is set back to its source values.
clean_tests.py [--go]    without --go it only lists what it would do"""
import json,os,sys; H=os.path.dirname(os.path.abspath(__file__)); sys.argv=[sys.argv[0],"https://<yourtenant>.sharepoint.com/sites/RoomReady"]+sys.argv[1:]
src=open(os.path.join(H,"provision_sp.py"),encoding="utf-8").read().rsplit("main()",1)[0]; exec(compile(src,"provision_sp.py","exec")); GO="--go" in sys.argv; me="keep"
for L in ("RR_Faults","RR_Blocks","RR_StatusLog"):
    D=SCH["lists"][L]; want={r["Title"]:r for r in rows(L,D,me)}; got=js("spo listitem list","--webUrl",q(SITE),"--listTitle",q(L),"--fields",q(",".join(["Id","Title"]+list(D["columns"]))))
    extra=[g for g in got if g["Title"] not in want]; print(L,len(got),"rows,",len(want),"in the source, test rows:",[(g["Id"],g["Title"],g.get("Room")) for g in extra])
    if len(extra)>20: sys.exit("too many: stop and look")
    if GO:
        for g in extra: m("request","--url",q(f"{SITE}/_api/web/lists/getbytitle('{L}')/items({g['Id']})/recycle()"),"--method post","--accept",q("application/json;odata=nometadata"))
    for g in got:
        r=want.get(g["Title"])
        if not r: continue
        ch={}
        for c,k in D["columns"].items():
            a,b=str(r.get(c,"") or ""),g.get(c)
            if k in("DateOnly","DateTime"):
                loc=(dt.datetime.fromisoformat(b.replace("Z","+00:00")).replace(tzinfo=None)+dt.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M") if b else ""
                if a!=(loc if k=="DateTime" else loc[:10]): ch[c]=(a+(" 12:00:00" if k=="DateOnly" else ":00")) if a else ""
            elif k=="Number":
                if a and float(a)!=float(b if b is not None else -1e9): ch[c]=a
            elif a!=(b or ""): ch[c]=a
        if ch:
            print("changed",L,g["Id"],g["Title"],ch)
            if GO: m("spo listitem set","--webUrl",q(SITE),"--listTitle",q(L),"--id",str(g["Id"]),*[f'--{c} {q(v)}' for c,v in ch.items()])

if GO: b=js("spo site recyclebinitem list","--siteUrl",q(SITE)); print("in the recycle bin:",len(b),sorted({x.get("Title") for x in b})[:14])
