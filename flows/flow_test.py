"""flow tests on test data. late: run RR Late rooms now. block: a test block typed into the list, first as Chief Engineer (must stay clean), then with your own role set to Technician (must be marked), then the role is put back.
runs: last runs of the four flows."""
import json,os,subprocess,sys,time,urllib.request,urllib.error
H=os.path.dirname(os.path.abspath(__file__)); IDS=json.load(open(os.path.join(H,"flow_ids.json"))); S="https://<yourtenant>.sharepoint.com/sites/RoomReady"; ENV="Default-<your-tenant-id>"; NW=0x08000000
def m(c):
    p=subprocess.run("m365 "+c,shell=True,capture_output=True,text=True,encoding="utf-8",errors="replace",creationflags=NW)
    if p.returncode: raise RuntimeError(p.stderr[-400:])
    return p.stdout
lst=lambda L,F:json.loads(m(f'spo listitem list --webUrl "{S}" --listTitle {L} --fields "{F}" --output json') or "[]")
def flow(meth,path,body=None):
    t=json.loads(subprocess.run(["az.cmd","account","get-access-token","--resource","https://service.flow.microsoft.com/","-o","json"],capture_output=True,text=True,creationflags=NW).stdout)["accessToken"]
    q=urllib.request.Request(f"https://api.flow.microsoft.com/providers/Microsoft.ProcessSimple/environments/{ENV}/flows/{path}{'&' if '?' in path else '?'}api-version=2016-11-01",method=meth,data=b"{}" if meth=="POST" else None); q.add_header("Authorization","Bearer "+t); q.add_header("Content-Type","application/json")
    try:
        with urllib.request.urlopen(q,timeout=90) as x: r=x.read().decode(); return x.status,(json.loads(r) if r else {})
    except urllib.error.HTTPError as e: return e.code,e.read().decode()[:600]
def fid(n):
    import sys as s; s.path.insert(0,os.path.join(H,"..","solution")); import dv
    r=dv.first("workflows",f"workflowid eq {IDS[n]}","resourceid,workflowid"); return r.get("resourceid") or r["workflowid"]
a=sys.argv[1]
if a in("late","runs"):
    if a=="late": print("run now",flow("POST",fid("RR Late rooms")+"/triggers/Recurrence/run")); time.sleep(40)
    for n in IDS:
        s,b=flow("GET",fid(n)+"/runs?$top=4"); print(n,s,[(x["properties"]["status"],x["properties"]["startTime"][11:19],(x["properties"].get("error") or {}).get("message","")[:160]) for x in b.get("value",[])] if isinstance(b,dict) else b)
if a=="block":
    me=[x for x in lst("RR_Staff","Id,Title,StaffRole,Email") if x["Email"]][0]; print("tester",me["Title"],me["StaffRole"])
    def add(t): return json.loads(m(f'spo listitem add --webUrl "{S}" --listTitle RR_Blocks --contentType Item --Title "{t}" --Room "ML-301" --Hotel ML --BlockType "Out of service" --Reason "Plumbing" --IsOpen Yes --Review No --FromDate "2026-12-26 12:00:00" --ReturnDate "2026-12-30 12:00:00" --SetBy "typed into the list" --output json'))["Id"]
    def state(i): return [x for x in lst("RR_Blocks","Id,Title,Review,ReviewReason") if x["Id"]==i][0]
    i=add("B-TEST-1"); time.sleep(100); print("as Chief Engineer",state(i))
    try:
        m(f'spo listitem set --webUrl "{S}" --listTitle RR_Staff --id {me["Id"]} --StaffRole Technician'); j=add("B-TEST-2")
        for _ in range(14):
            time.sleep(10); x=state(j)
            if x["Review"]=="Yes": break
        print("as Technician",x)
    finally: m(f'spo listitem set --webUrl "{S}" --listTitle RR_Staff --id {me["Id"]} --StaffRole "Chief Engineer"'); print("role now",[x["StaffRole"] for x in lst("RR_Staff","Id,Email,StaffRole") if x["Email"]])
if a in("late","block"): [print(x) for x in lst("RR_StatusLog","Id,Title,RefID,Hotel,Room,Detail")[-6:]]
