"""create the empty solution RoomReady (publisher tujuhserai, prefix tsr) in your environment by importing an empty package. Refuses if it exists."""
import json, os, re, shutil, subprocess, zipfile
NW=0x08000000; B=os.path.expandvars(r"%LOCALAPPDATA%\room_ready"); os.makedirs(B,exist_ok=True)
def r(a,to=900,n=1800):
    p=subprocess.run([shutil.which(a[0])]+a[1:],cwd=B,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=to,creationflags=NW)
    print("$"," ".join(a),"rc",p.returncode); print((p.stdout+" | "+p.stderr)[-n:].encode("ascii","replace").decode(),flush=True); return p
D="https://<yourorg>.crm.dynamics.com"
z=os.path.join(B,"RoomReady.zip")
sol="""<?xml version="1.0" encoding="utf-8"?>
<ImportExportXml version="9.2.0.0" SolutionPackageVersion="9.2" languagecode="1033" generatedBy="CrmLive" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><SolutionManifest><UniqueName>RoomReady</UniqueName><LocalizedNames><LocalizedName description="Room Ready" languagecode="1033"/></LocalizedNames><Descriptions/><Version>1.0.0.0</Version><Managed>0</Managed><Publisher><UniqueName>tujuhserai</UniqueName><LocalizedNames><LocalizedName description="Tujuh Serai (sample)" languagecode="1033"/></LocalizedNames><Descriptions/><EMailAddress xsi:nil="true"/><SupportingWebsiteUrl xsi:nil="true"/><CustomizationPrefix>tsr</CustomizationPrefix><CustomizationOptionValuePrefix>45450</CustomizationOptionValuePrefix><Addresses/></Publisher><RootComponents/><MissingDependencies/></SolutionManifest></ImportExportXml>"""
cus="""<?xml version="1.0" encoding="utf-8"?>
<ImportExportXml xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><Entities/><Roles/><Workflows/><FieldSecurityProfiles/><Templates/><EntityMaps/><EntityRelationships/><OrganizationSettings/><optionsets/><CustomControls/><EntityDataProviders/><Languages><Language>1033</Language></Languages></ImportExportXml>"""
ct="""<?xml version="1.0" encoding="utf-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/octet-stream"/></Types>"""
with zipfile.ZipFile(z,"w",zipfile.ZIP_DEFLATED) as f: f.writestr("[Content_Types].xml",ct); f.writestr("solution.xml",sol); f.writestr("customizations.xml",cus)
p=subprocess.run([shutil.which("pac"),"solution","list","--environment",D],capture_output=True,text=True,encoding="utf-8",errors="replace",creationflags=NW)
if "RoomReady " in p.stdout: print("exists already"); raise SystemExit(0)
r(["pac","solution","import","--path",z,"--environment",D])
q=r(["pac","solution","list","--environment",D],n=200); print("INSTALLED","RoomReady " in q.stdout)
