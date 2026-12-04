const $=<T extends HTMLElement>(id:string)=>document.getElementById(id) as T;
async function send(action:string,extra:object={}){
  $('error').textContent='';
  if(action==='speak'||action==='studio')await chrome.storage.local.remove('error');
  const result=await chrome.runtime.sendMessage({target:'background',action,...extra});
  if(!result.ok)throw Error(result.error);
  return result.result;
}
function safe(action:()=>Promise<any>){action().catch(e=>{$('error').textContent=String(e);});}
$('speak').onclick=()=>safe(()=>send('speak',{text:$<HTMLTextAreaElement>('text').value}));
$('studio').onclick=()=>safe(()=>send('studio',{text:$<HTMLTextAreaElement>('text').value}));
$('pause').onclick=()=>safe(()=>send('control',{control:'pause'}));
$('stop').onclick=()=>safe(()=>send('control',{control:'stop'}));
$('shutdown').onclick=()=>safe(()=>send('shutdown'));
$('voice').onchange=()=>chrome.storage.local.set({voice:$<HTMLSelectElement>('voice').value});
$('rate').oninput=()=>safe(()=>send('control',{control:'rate',value:$<HTMLInputElement>('rate').value}));
$('volume').oninput=()=>safe(()=>send('control',{control:'volume',value:$<HTMLInputElement>('volume').value}));
$('miniPlayer').onchange=()=>chrome.storage.local.set({miniPlayer:$<HTMLInputElement>('miniPlayer').checked});
$('shortcuts').onclick=()=>chrome.tabs.create({url:'chrome://extensions/shortcuts'});
function render(player:any){$('status').textContent=player?.active?(player.paused?'Пауза':'Активная озвучка'):'LocalVoice не запущен. Приложение автоматически запустится при озвучивании';$('current').textContent=player?.text||'';$<HTMLProgressElement>('progress').value=player?.progress||0;$('pause').textContent=player?.paused?'Продолжить':'Пауза';}
chrome.storage.local.get(['voices','voice','version','player','miniPlayer','error']).then(data=>{
  $('version').textContent='v'+(data.version||chrome.runtime.getManifest().version);
  for(const v of data.voices||[]){const option=document.createElement('option');option.value=v.id;option.textContent=v.name;$('voice').append(option);}
  if(data.voice)$<HTMLSelectElement>('voice').value=data.voice;
  $<HTMLInputElement>('miniPlayer').checked=data.miniPlayer!==false;
  $('error').textContent=data.error||'';render(data.player);
});
chrome.storage.onChanged.addListener(changes=>{if(changes.player)render(changes.player.newValue);});
send('updates').catch(()=>{});
