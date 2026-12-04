import {chromium} from '../.tools/qa/node_modules/playwright/index.mjs';
import {mkdir,readFile,access} from 'node:fs/promises';
import path from 'node:path';
const root=path.resolve(import.meta.dirname,'..');const profile=path.join(root,'.runtime/extension-qa-profile');
const extension=path.join(root,'extension/dist');const brand=JSON.parse(await readFile(path.join(root,'brand.json'),'utf8'));
const connection=path.join(process.env.LOCALAPPDATA,'LocalVoice/connection.json');
async function exists(file){try{await access(file);return true;}catch{return false;}}
if(await exists(connection))throw Error('An existing LocalVoice session must be closed before this isolated QA');
await mkdir(profile,{recursive:true});
const context=await chromium.launchPersistentContext(profile,{executablePath:chromium.executablePath(),headless:true,
  args:[`--disable-extensions-except=${extension}`,`--load-extension=${extension}`]});
try{
  const worker=context.serviceWorkers()[0]||await context.waitForEvent('serviceworker');
  await worker.evaluate(()=>chrome.storage.local.remove('error'));
  if(!worker.url().includes(brand.extension_id))throw Error('Extension ID mismatch: '+worker.url());
  const popup=await context.newPage();await popup.goto(`chrome-extension://${brand.extension_id}/popup.html`);
  await popup.locator('#status').waitFor();await new Promise(r=>setTimeout(r,1500));
  if(await exists(connection))throw Error('Opening popup started backend');
  await popup.locator('#text').fill('Доброе утро! Это проверка озвучивания из браузера.');
  await popup.locator('#speak').click();
  for(let i=0;i<80;i++){
    const data=await worker.evaluate(()=>chrome.storage.local.get(['error','player']));
    if(data.error)throw Error(data.error);
    if(data.player?.active)break;
    await new Promise(r=>setTimeout(r,250));
  }
  const info=JSON.parse(await readFile(connection,'utf8'));
  await popup.close();
  let observedProgress=false;
  for(let i=0;i<400;i++){
    const data=await worker.evaluate(()=>chrome.storage.local.get(['player','error']));
    if(data.error)throw Error(data.error);
    if(data.player?.error)throw Error(data.player.error);
    if(data.player?.progress>0)observedProgress=true;
    if(observedProgress && !data.player?.active)break;
    await new Promise(r=>setTimeout(r,250));
  }
  if(!observedProgress)throw Error('No real generated audio was observed');
  if(await worker.evaluate(()=>chrome.offscreen.hasDocument()))throw Error('Offscreen document did not close');
  for(let i=0;i<60 && await exists(connection);i++)await new Promise(r=>setTimeout(r,100));
  if(await exists(connection))throw Error('Backend did not stop after playback');
  console.log(JSON.stringify({browser:'Chrome for Testing',version:context.browser()?.version(),native_host:true,popup_does_not_start_backend:true,real_synthesis:true,playback_after_popup_closed:true,offscreen_closed:true,backend_stopped:true,pid:info.pid}));
}finally{await context.close();}
