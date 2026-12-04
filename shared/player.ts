export interface Chunk {index:number;text:string;file:string;duration:number}
export interface Job {id:string;text:string;voice:string;state:string;chunks:Chunk[];progress:number;error:string|null;duration?:number;created:number;playback:string}
export type Api = <T=any>(path:string,method?:string,body?:unknown)=>Promise<T>;

/** A single audio element owns playback; network audio always uses authenticated fetch. */
export class Player {
  audio = new Audio();
  job: Job|null = null;
  index=0;
  paused=false;
  playing=false;
  error='';
  saved=false;
  generation=0;
  private objectUrl='';
  private initialSeek=0;
  onChange:()=>void=()=>{};
  constructor(private api:Api, private fetchAudio:(path:string)=>Promise<Blob>) {
    try{const value=JSON.parse(localStorage.getItem('lovox-playback')||'{}');this.preferences(value.rate||1,value.volume??1);}catch{/* Browser storage can be disabled. */}
    this.audio.onplay=()=>{document.querySelectorAll('audio').forEach(audio=>{if(audio!==this.audio)audio.pause();});};
    document.addEventListener('play',event=>{if(event.target instanceof HTMLAudioElement&&event.target!==this.audio){this.audio.pause();this.paused=true;this.playing=false;this.onChange();}},true);
    this.audio.onended=()=>{this.playing=false;if(!this.saved)this.index++;this.onChange();};
    this.audio.ontimeupdate=()=>this.onChange();
    this.audio.onerror=()=>{this.error='Не удалось воспроизвести аудио';this.playing=false;this.onChange();};
  }
  preferences(rate:number,volume:number){
    this.audio.playbackRate=Math.max(.5,Math.min(2,rate));this.audio.volume=Math.max(0,Math.min(1,volume));
    try{localStorage.setItem('lovox-playback',JSON.stringify({rate:this.audio.playbackRate,volume:this.audio.volume}));}catch{/* Playback remains available without storage. */}
  }
  async attach(job:Job,position=0) {
    await this.stop(false);
    this.job=job; this.index=0; this.paused=false; this.error='';
    while(this.index<job.chunks.length-1&&position>=job.chunks[this.index].duration){position-=job.chunks[this.index].duration;this.index++;}
    this.initialSeek=position;
    this.saved=false;
    const generation=++this.generation;
    this.loop(generation).catch(e=>{this.error=String(e);this.onChange();});
  }
  async playFile(job:Job,position=0,autoplay=true) {
    await this.stop(false);
    this.job=job;this.saved=true;this.paused=false;this.error='';
    const generation=++this.generation;
    const blob=await this.fetchAudio(`/api/audio/${job.id}/full.wav`);
    if(generation!==this.generation)return;
    this.objectUrl=URL.createObjectURL(blob);
    const metadata=new Promise<void>((resolve,reject)=>{this.audio.addEventListener('loadedmetadata',()=>resolve(),{once:true});this.audio.addEventListener('error',()=>reject(Error('Не удалось прочитать аудиофайл')),{once:true});});
    this.audio.src=this.objectUrl;await metadata;
    if(generation!==this.generation)return;
    if(position)this.audio.currentTime=Math.min(position,this.audio.duration||0);
    this.paused=!autoplay;if(autoplay){await this.audio.play();this.playing=true;}this.onChange();
  }
  async preview(blob:Blob) {
    await this.stop(false);this.saved=true;this.objectUrl=URL.createObjectURL(blob);
    this.audio.src=this.objectUrl;await this.audio.play();this.playing=true;this.onChange();
  }
  seek(fraction:number) {
    if(this.saved&&Number.isFinite(this.audio.duration))this.audio.currentTime=Math.max(0,Math.min(1,fraction))*this.audio.duration;
    this.onChange();
  }
  private async loop(generation:number) {
    while(generation===this.generation && this.job) {
      const current=await this.api<Job>('/api/jobs/'+this.job.id);
      if(generation!==this.generation)return;
      this.job=current; this.onChange();
      if(current.state==='error'){this.error=current.error||'Ошибка синтеза';break;}
      if(current.state==='cancelled')break;
      if(!this.paused && !this.playing && current.chunks[this.index]) {
        const chunk=current.chunks[this.index];
        const blob=await this.fetchAudio(`/api/audio/${current.id}/${chunk.file}`);
        if(generation!==this.generation)return;
        if(this.objectUrl)URL.revokeObjectURL(this.objectUrl);
        this.objectUrl=URL.createObjectURL(blob);this.audio.src=this.objectUrl;
        this.playing=true;
        try { await this.audio.play();if(this.initialSeek){this.audio.currentTime=Math.min(this.initialSeek,this.audio.duration||0);this.initialSeek=0;} }
        catch { this.paused=true;this.playing=false;this.error='Нажмите «Продолжить», чтобы разрешить звук'; }
        await this.api(`/api/jobs/${current.id}/playback`,'POST',{state:this.paused?'paused':'playing'});
      }
      if(['ready','completed'].includes(current.state) && this.index>=current.chunks.length && !this.playing) {
        await this.api(`/api/jobs/${current.id}/playback`,'POST',{state:'completed'});
        break;
      }
      await new Promise(resolve=>setTimeout(resolve,300));
    }
    if(generation===this.generation){this.playing=false;this.onChange();}
  }
  async toggle() {
    this.paused=!this.paused;
    if(this.paused){this.audio.pause();}
    else if(this.audio.src && !this.audio.ended){await this.audio.play();this.playing=true;this.error='';}
    if(this.job)await this.api(`/api/jobs/${this.job.id}/playback`,'POST',{state:this.paused?'paused':'playing'});
    this.onChange();
  }
  async seekChunk(delta:number) {
    if(!this.job)return;
    if(this.saved){this.seek((this.audio.currentTime+delta*10)/(this.audio.duration||1));return;}
    this.audio.pause();this.playing=false;this.audio.removeAttribute('src');
    this.index=Math.max(0,Math.min(this.job.chunks.length-1,this.index+delta));this.onChange();
  }
  async stop(cancel=true) {
    const previous=this.job;
    this.generation++;this.audio.pause();this.audio.removeAttribute('src');
    this.playing=false;this.paused=false;
    if(this.objectUrl){URL.revokeObjectURL(this.objectUrl);this.objectUrl='';}
    if(previous)await this.api(`/api/jobs/${previous.id}/${cancel?'cancel':'playback'}`,'POST',cancel?undefined:{state:'completed'}).catch(()=>{});
    this.job=null;this.saved=false;this.onChange();
  }
}
