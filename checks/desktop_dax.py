"""Run a DAX file against an open Desktop model and save the rows as JSON.  desktop_dax.py <port> <in.dax> <out.json>
Uses the ADOMD client that ships with Power BI Desktop, from Windows PowerShell. Read only."""
import glob,json,os,subprocess,sys,tempfile
port,src,out=sys.argv[1:4]; E=os.getcwd()
src=os.path.join(E,src); out=os.path.join(E,out)
b=os.path.dirname(subprocess.run(["powershell","-NoProfile","-Command","(Get-Process PBIDesktop)[0].Path"],capture_output=True,text=True,creationflags=0x08000000).stdout.strip())
d=[p for p in (os.path.join(b,n) for n in ("Microsoft.PowerBI.AdomdClient.dll","Microsoft.AnalysisServices.AdomdClient.dll")) if os.path.exists(p)]
print("dll",d)
if not d: print([f for f in os.listdir(b) if "dom" in f.lower()]); sys.exit(3)
ps=r'''
$ErrorActionPreference="Stop"; [Reflection.Assembly]::LoadFrom("%s") | Out-Null
$c=New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:%s"); $c.Open()
$m=$c.CreateCommand(); $m.CommandText=[IO.File]::ReadAllText("%s",[Text.Encoding]::UTF8); $r=$m.ExecuteReader(); $all=@()
do { $rows=New-Object System.Collections.ArrayList; while($r.Read()){ $o=[ordered]@{}; for($i=0;$i -lt $r.FieldCount;$i++){ $v=$r.GetValue($i); if($v -is [DBNull]){$v=$null}; if($v -is [DateTime]){$v=$v.ToString("yyyy-MM-dd HH:mm:ss")}; $o[$r.GetName($i)]=$v }; [void]$rows.Add([pscustomobject]$o) }; $all+=,@($rows) } while($r.NextResult())
$c.Close(); $j=ConvertTo-Json -InputObject @($all) -Depth 6 -Compress; [IO.File]::WriteAllText("%s",$j,(New-Object Text.UTF8Encoding($false)))
'''%(d[0],port,src,out)
f=os.path.join(tempfile.gettempdir(),"rr_daxq_%d.ps1"%os.getpid()); open(f,"w",encoding="utf-8-sig").write(ps)
for sh in ("powershell",):
    try: p=subprocess.run([sh,"-NoProfile","-ExecutionPolicy","Bypass","-File",f],capture_output=True,text=True,encoding="utf-8",errors="replace",creationflags=0x08000000,timeout=600)
    except FileNotFoundError: continue
    print(sh,p.returncode,p.stderr[:900].encode("ascii","replace").decode())
    if p.returncode==0:
        a=json.load(open(out,encoding="utf-8")); print("result sets",len(a),"rows",[len(x) for x in a]); break
else: sys.exit(1)
