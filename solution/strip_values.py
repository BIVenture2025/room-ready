"""Take environment variable VALUES out of the solution RoomReady, so the package carries definitions only. The values stay in the environment.
Also gives the site variable a neutral label. Safe to run again."""
import os,sys; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import dv
s=dv.first("solutions","uniquename eq 'RoomReady'","solutionid")["solutionid"]
st,b,_=dv.req("GET",f"solutioncomponents?$filter=_solutionid_value%20eq%20{s}%20and%20componenttype%20eq%20381&$select=objectid"); ids=[x["objectid"] for x in b["value"]]; print("values in the solution",len(ids))
for i in ids:
    st,b,_=dv.req("POST","RemoveSolutionComponent",{"SolutionComponent":{"@odata.type":"Microsoft.Dynamics.CRM.solutioncomponent","solutioncomponentid":i},"ComponentType":381,"SolutionUniqueName":"RoomReady"}); print(i,st,"" if st<400 else str(b)[:300])
st,b,_=dv.req("GET","environmentvariabledefinitions?$filter=startswith(displayname,'Room%20Ready%20(')&$select=displayname,schemaname")
for x in b["value"]:
    print("rename",x["schemaname"]); st,r,_=dv.req("PATCH",f"environmentvariabledefinitions({x['environmentvariabledefinitionid']})",{"displayname":"RR site for the app"}); print(st,"" if st<400 else str(r)[:300])
st,b,_=dv.req("GET","environmentvariablevalues?$select=value&$expand=EnvironmentVariableDefinitionId($select=schemaname)"); v=[x for x in b["value"] if x["EnvironmentVariableDefinitionId"]["schemaname"].startswith("tsr_shared_sharepointonline")]; print("values still set in the environment",len(v))
