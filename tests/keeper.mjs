// Keeps one visible test browser open so you sign in once and several scripts can use it. Closes after 3 hours or when STOP_KEEPER exists; the temporary profile goes with it.
import { chromium } from '@playwright/test'; import fs from 'fs';
const T='<your-tenant-id>', A='<your-app-id>'; if(fs.existsSync('STOP_KEEPER')) fs.unlinkSync('STOP_KEEPER');
const s=await chromium.launch({headless:false,args:['--remote-debugging-port=9333']}); const b=await chromium.connectOverCDP('http://127.0.0.1:9333'); const c=b.contexts()[0]; const p=c.pages()[0]||await c.newPage();
await p.goto(`https://apps.powerapps.com/play/e/Default-${T}/a/${A}?tenantId=${T}&hidenavbar=true`,{waitUntil:'domcontentloaded',timeout:90000}).catch(()=>{}); await p.bringToFront(); fs.writeFileSync('keeper.log','open '+new Date().toISOString());
const t0=Date.now(); while(Date.now()-t0<3*3600e3&&!fs.existsSync('STOP_KEEPER')&&s.isConnected()) await new Promise(r=>setTimeout(r,3000)); await s.close().catch(()=>{}); fs.writeFileSync('keeper.log','closed '+new Date().toISOString());
