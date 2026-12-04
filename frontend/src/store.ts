import {defineStore} from 'pinia';
import {ref,markRaw} from 'vue';
import {Player,type Api} from '../../shared/player';

export const useStudio=defineStore('studio',()=>{
  const fragment=new URLSearchParams(location.hash.slice(1));
  const token=fragment.get('token')||sessionStorage.getItem('localvoice-token')||'';
  if(token)sessionStorage.setItem('localvoice-token',token);
  const handoff=fragment.get('handoff');
  history.replaceState(null,'',location.pathname);
  const error=ref(''),status=ref<any>({state:'READY'}),voices=ref<any[]>([]),settings=ref<any>({}),tick=ref(0);
  const text=ref(''),voice=ref(''),session=ref('');
  const api:Api=async(path,method='GET',body?:unknown)=>{
    const response=await fetch(path,{method,headers:{Authorization:'Bearer '+token,...(body && !(body instanceof FormData)?{'Content-Type':'application/json'}:{})},
      body:body instanceof FormData?body:body?JSON.stringify(body):undefined});
    if(!response.ok){const data=await response.json().catch(()=>({detail:'Сервер недоступен'}));throw new Error(typeof data.detail==='string'?data.detail:'Проверьте введённые данные');}
    return response.json();
  };
  const blob=async(path:string)=>{
    const response=await fetch(path,{headers:{Authorization:'Bearer '+token}});
    if(!response.ok){const data=await response.json();throw new Error(data.detail||'Аудиофайл недоступен');}
    return response.blob();
  };
  const player=markRaw(new Player(api,blob));player.onChange=()=>tick.value++;
  let heartbeat:number|undefined;
  async function refresh(){status.value=await api('/api/status');voices.value=await api('/api/voices');}
  async function init(){
    if(!token){error.value='Откройте студию через расширение LocalVoice или scripts/open_studio.py.';return;}
    try{
      session.value=(await api('/api/sessions','POST')).id;
      settings.value=await api('/api/settings');
      await refresh();voice.value=settings.value.default_voice;
      if(handoff)text.value=(await api('/api/handoff/'+handoff)).text;
      heartbeat=window.setInterval(async()=>{try{await api(`/api/sessions/${session.value}/heartbeat`,'POST');await refresh();}catch(e){error.value=String(e);clearInterval(heartbeat);}},8000);
    }catch(e){error.value=String(e);}
  }
  async function speak(start=true){
    const job=await api('/api/jobs','POST',{text:text.value,voice:voice.value,start});
    if(start)await player.attach(job);
    return job;
  }
  async function download(path:string,filename:string){const url=URL.createObjectURL(await blob(path));const a=document.createElement('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}
  async function close(){clearInterval(heartbeat);await player.stop();if(session.value)await api('/api/sessions/'+session.value,'DELETE');status.value={state:'STOPPED'};}
  addEventListener('pagehide',()=>{clearInterval(heartbeat);if(session.value)fetch('/api/sessions/'+session.value,{method:'DELETE',headers:{Authorization:'Bearer '+token},keepalive:true}).catch(()=>{});});
  return {api,blob,error,status,voices,settings,text,voice,player,tick,init,refresh,speak,download,close};
});
