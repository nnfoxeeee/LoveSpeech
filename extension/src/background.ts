interface Connection {url:string;token:string;session:string;version:string}
let port:chrome.runtime.Port|null=null;
let pending=new Map<string,{resolve:(value:any)=>void;reject:(reason:any)=>void;timer:ReturnType<typeof setTimeout>}>();
let connection:Connection|null=null;
let connecting:Promise<Connection>|null=null;
let creatingOffscreen:Promise<void>|null=null;

async function native(command:string):Promise<any>{
  if(!port){
    const brand=await (await fetch(chrome.runtime.getURL('brand.json'))).json();
    port=chrome.runtime.connectNative(brand.native_host);
    port.onMessage.addListener(message=>{const task=pending.get(message.id);if(!task)return;clearTimeout(task.timer);pending.delete(message.id);message.ok?task.resolve(message.result):task.reject(Error(message.error));});
    port.onDisconnect.addListener(()=>{const error=chrome.runtime.lastError?.message||'Соединение с LocalVoice закрыто';for(const task of pending.values()){clearTimeout(task.timer);task.reject(Error(error));}pending.clear();port=null;connection=null;});
  }
  return new Promise((resolve,reject)=>{const id=crypto.randomUUID();const timer=setTimeout(()=>{pending.delete(id);reject(Error('LocalVoice не ответил вовремя. Проверьте установку локального компонента.'));},20000);pending.set(id,{resolve,reject,timer});port!.postMessage({id,version:1,command});});
}
async function ensure():Promise<Connection>{
  if(connection)return connection;
  if(!connecting)connecting=native('start_session').then(async(info:Connection)=>{connection=info;await chrome.storage.session.set({connection:info});return info;}).finally(()=>{connecting=null;});
  return connecting;
}
async function api(path:string,method='GET',body?:unknown){
  const c=await ensure();const response=await fetch(c.url+path,{method,headers:{Authorization:'Bearer '+c.token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
  const data=await response.json();if(!response.ok)throw Error(data.detail||'Ошибка LocalVoice');return data;
}
async function release(){
  if(port){try{await native('release_session');}finally{port?.disconnect();port=null;}}
  connection=null;await chrome.storage.session.remove('connection');
}
async function offscreen(){
  if(await chrome.offscreen.hasDocument())return;
  if(!creatingOffscreen)creatingOffscreen=chrome.offscreen.createDocument({url:'offscreen.html',reasons:[chrome.offscreen.Reason.AUDIO_PLAYBACK,chrome.offscreen.Reason.BLOBS],justification:'Воспроизведение Blob-аудиофрагментов активной пользовательской озвучки после закрытия popup'}).finally(()=>{creatingOffscreen=null;});
  await creatingOffscreen;
}
async function selected(tabId:number,article=false){
  const results=await chrome.scripting.executeScript({target:{tabId},func:(whole:boolean)=>{
    if(!whole)return window.getSelection()?.toString()||'';
    const source=document.querySelector('article')||document.querySelector('main')||document.body;
    const clone=source.cloneNode(true) as HTMLElement;clone.querySelectorAll('script,style,nav,header,footer,aside,form,[role="navigation"],.advertisement').forEach(n=>n.remove());return clone.innerText||clone.textContent||'';
  },args:[article]});return results[0]?.result||'';
}
async function speak(text:string,tabId?:number,personal=false){
  if(!text.trim())throw Error('Сначала выделите текст или введите его в поле.');
  const settings=await api('/api/settings');
  const cached=await chrome.storage.local.get(['voice','miniPlayer']);
  const voice=personal?settings.personal_voice:(cached.voice||settings.default_voice);
  if(!voice)throw Error('Сначала создайте и назначьте основной персональный голос в студии.');
  const job=await api('/api/jobs','POST',{text,voice,start:true});
  await chrome.storage.local.set({voices:await api('/api/voices'),version:(await ensure()).version});
  await offscreen();
  await chrome.runtime.sendMessage({target:'offscreen',action:'enqueue',connection:await ensure(),job});
  if(tabId && cached.miniPlayer!==false){try{await chrome.scripting.executeScript({target:{tabId},files:['content.js']});}catch{/* Protected browser pages remain controllable in popup. */}}
}
async function studio(text=''){
  const c=await ensure();let handoff='';if(text)handoff=(await api('/api/handoff','POST',{text,voice:'Ava',start:false})).id;
  await chrome.tabs.create({url:c.url+'/#token='+encodeURIComponent(c.token)+(handoff?'&handoff='+handoff:'')});
  // Studio acquires its own lease. Only this bounded handover uses a temporary timer.
  setTimeout(()=>{chrome.offscreen.hasDocument().then(active=>{if(!active)release().catch(()=>{});});},15000);
}
async function menus(){
  await chrome.contextMenus.removeAll();
  chrome.contextMenus.create({id:'localvoice',title:'LocalVoice',contexts:['selection','page']});
  for(const [id,title] of [['speak','Озвучить текст'],['personal','Озвучить моим голосом'],['article','Озвучить всю статью'],['queue','Добавить в очередь'],['studio','Открыть в веб-студии']])chrome.contextMenus.create({id,title,parentId:'localvoice',contexts:['selection','page']});
}
chrome.runtime.onInstalled.addListener(()=>{menus();});
chrome.contextMenus.onClicked.addListener(async(info,tab)=>{
  try{
    const text=info.menuItemId==='article'&&tab?.id?await selected(tab.id,true):info.selectionText||'';
    if(info.menuItemId==='studio')await studio(text);else await speak(text,tab?.id,info.menuItemId==='personal');
  }catch(e){await chrome.storage.local.set({error:String(e)});await release();}
});
chrome.commands.onCommand.addListener(async command=>{
  try{const [tab]=await chrome.tabs.query({active:true,currentWindow:true});if(command==='speak'&&tab?.id)await speak(await selected(tab.id),tab.id);else if(command==='studio')await studio();else await chrome.runtime.sendMessage({target:'offscreen',action:command});}catch(e){await chrome.storage.local.set({error:String(e)});}
});
async function updates(force=false){
  const brand=await (await fetch(chrome.runtime.getURL('brand.json'))).json();
  if(!brand.github_owner||!brand.github_repo)return {configured:false};
  const cached=await chrome.storage.local.get(['updateChecked','updateETag','update']);
  if(!force && Date.now()-(cached.updateChecked||0)<21600000)return cached.update;
  const response=await fetch(`https://api.github.com/repos/${brand.github_owner}/${brand.github_repo}/releases/latest`,{headers:cached.updateETag?{'If-None-Match':cached.updateETag}:{}});
  if(response.status===304){await chrome.storage.local.set({updateChecked:Date.now()});return cached.update;}
  if(response.status===404){await chrome.storage.local.set({updateChecked:Date.now(),update:null});return null;}
  if(!response.ok)throw Error('Не удалось проверить GitHub Releases');
  const release=await response.json();if(release.draft||release.prerelease)return null;
  const update={version:release.tag_name,url:release.html_url};
  await chrome.storage.local.set({update,updateChecked:Date.now(),updateETag:response.headers.get('etag')});return update;
}
chrome.runtime.onMessage.addListener((message,_sender,respond)=>{
  if(message.target!=='background')return;
  (async()=>{
    if(message.action==='speak'){const [tab]=await chrome.tabs.query({active:true,currentWindow:true});await speak(message.text,tab?.id);}
    else if(message.action==='studio')await studio(message.text||'');
    else if(message.action==='shutdown'){if(port)await native('shutdown');if(await chrome.offscreen.hasDocument())await chrome.runtime.sendMessage({target:'offscreen',action:'stop'});await release();}
    else if(message.action==='finished'){
      await chrome.storage.local.set({player:{active:false}});await release();
      if(await chrome.offscreen.hasDocument())await chrome.offscreen.closeDocument();
      for(const tab of await chrome.tabs.query({})){if(tab.id)chrome.tabs.sendMessage(tab.id,{target:'content',action:'remove'}).catch(()=>{});}
    }
    else if(message.action==='state'){
      await chrome.storage.local.set({player:message.state});
      for(const tab of await chrome.tabs.query({})){if(tab.id)chrome.tabs.sendMessage(tab.id,{target:'content',action:'state',state:message.state}).catch(()=>{});}
    }
    else if(message.action==='control'){
      if(await chrome.offscreen.hasDocument())return chrome.runtime.sendMessage({target:'offscreen',action:message.control,value:message.value});
    }
    else if(message.action==='updates')return updates(message.force);
    return {ok:true};
  })().then(result=>respond({ok:true,result})).catch(async e=>{
    if(message.action==='updates')await chrome.storage.local.set({updateError:String(e)});
    else await chrome.storage.local.set({error:String(e)});
    if(message.action!=='updates' && !(await chrome.offscreen.hasDocument()))await release().catch(()=>{});
    respond({ok:false,error:String(e)});
  });
  return true;
});
