"""Export the solution RoomReady from your own environment, unmanaged and managed. Read-only on the tenant.
python export_solution.py     writes packages/RoomReady_<version>[_managed].zip and lists what is inside
Keep your own export private: an exported canvas app carries the address of the environment and the site it came from."""
import base64, io, os, re, sys, zipfile
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H); import dv
S="RoomReady"; OUT=os.path.join(H,"..","packages")
row=dv.first("solutions",f"uniquename eq '{S}'","version,solutionid,ismanaged")
if not row: sys.exit("solution not found: run create_solution.py first")
print("solution",row["version"],"managed here:",row["ismanaged"])
st,b,_=dv.req("GET",f"msdyn_solutioncomponentsummaries?$filter=msdyn_solutionid%20eq%20{row['solutionid']}&$select=msdyn_displayname,msdyn_name,msdyn_componenttypename")
for x in (b.get("value",[]) if isinstance(b,dict) else []): print("  ",x.get("msdyn_componenttypename"),"|",x.get("msdyn_displayname") or x.get("msdyn_name"))
os.makedirs(OUT,exist_ok=True)
for m in (False,True):
    st,b,_=dv.req("POST","ExportSolution",{"SolutionName":S,"Managed":m})
    if st>=400: sys.exit(f"export failed {st} {str(b)[:600]}")
    d=base64.b64decode(b["ExportSolutionFile"]); f=os.path.join(OUT,f"{S}_{row['version'].replace('.','_')}{'_managed' if m else ''}.zip"); open(f,"wb").write(d); z=zipfile.ZipFile(io.BytesIO(d)); print("wrote",os.path.basename(f),len(d),"bytes",len(z.namelist()),"files")
print("\n".join(z.namelist()))
