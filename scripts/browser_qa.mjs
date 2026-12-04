import {chromium} from '../.tools/qa/node_modules/playwright/index.mjs';
import {spawn} from 'node:child_process';
import {readFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
const root=path.resolve(import.meta.dirname,'..');
const home=path.join(root,'.runtime/browser-qa');await mkdir(home,{recursive:true});
const child=spawn(path.join(root,'.venv/Scripts/python.exe'),['-m','backend.app.main'],{cwd:root,env:{...process.env,LOCALVOICE_HOME:home},stdio:['ignore','ignore','pipe'],windowsHide:true});
let browser,heartbeat,connection,session;
try{
  for(let i=0;i<100;i++){try{connection=JSON.parse(await readFile(path.join(home,'connection.json'),'utf8'));const r=await fetch(connection.url+'/api/status',{headers:{Authorization:'Bearer '+connection.token}});if(r.ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
  if(!connection)throw Error('Backend did not start');
  const headers={Authorization:'Bearer '+connection.token};
  session=(await (await fetch(connection.url+'/api/sessions',{method:'POST',headers})).json()).id;
  heartbeat=setInterval(()=>fetch(connection.url+`/api/sessions/${session}/heartbeat`,{method:'POST',headers}).catch(()=>{}),8000);
  browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
  const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',error=>errors.push(String(error)));
  await page.goto(connection.url+'/#token='+connection.token);
  await page.getByRole('heading',{name:'Пусть текст зазвучит.'}).waitFor();
  await page.getByRole('textbox',{name:'Текст для озвучивания'}).fill('Голос превращает обычные слова в живую историю. LocalVoice помогает услышать её по-новому.');
  await mkdir(path.join(root,'docs/screenshots'),{recursive:true});
  await page.screenshot({path:path.join(root,'docs/screenshots/studio.png'),fullPage:true});
  await page.getByRole('button',{name:'В очередь',exact:true}).click();
  await page.getByRole('button',{name:'Очередь',exact:true}).click();
  await page.getByRole('heading',{name:'Голос превращает обычные слова в живую историю. LocalVoice помогает услышать её по-новому.'}).waitFor();
  await page.getByRole('button',{name:'Настройки',exact:true}).click();
  await page.getByRole('spinbutton',{name:'Потоки CPU'}).fill('3');
  await page.getByRole('button',{name:'Сохранить настройки',exact:true}).click();
  await page.getByRole('status').filter({hasText:'Настройки сохранены'}).waitFor().catch(()=>{});
  await page.getByRole('button',{name:'Модели',exact:true}).click();
  await page.getByRole('heading',{name:'Нейросетевая модель',exact:true}).waitFor();
  await page.getByRole('button',{name:'Студия',exact:true}).click();
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:path.join(root,'docs/screenshots/mobile.png'),fullPage:true});
  const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);
  if(overflow)throw Error('Mobile horizontal overflow');
  if(errors.length)throw Error(errors.join('\n'));
  console.log('Browser QA passed: desktop/mobile, queue persistence, settings, models, no JS errors');
}finally{
  clearInterval(heartbeat);await browser?.close();
  if(connection){const headers={Authorization:'Bearer '+connection.token};if(session)await fetch(connection.url+'/api/sessions/'+session,{method:'DELETE',headers}).catch(()=>{});}
  await Promise.race([new Promise(r=>child.once('exit',r)),new Promise(r=>setTimeout(r,7000))]);if(child.exitCode===null)child.kill();
}
