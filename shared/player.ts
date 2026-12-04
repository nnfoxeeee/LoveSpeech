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
  generation=0;
  private objectUrl='';
  onChange:()=>void=()=>{};
  constructor(private api:Api, private fetchAudio:(path:string)=>Promise<Blob>) {
    this.audio.onended=()=>{this.playing=false;this.index++;this.onChange();};
    this.audio.ontimeupdate=()=>this.onChange();
    this.audio.onerror=()=>{this.error='Не удалось воспроизвести аудио';this.playing=false;this.onChange();};
  }
  async attach(job:Job) {
    await this.stop(false);
    this.job=job; this.index=0; this.paused=false; this.error='';
    const generation=++this.generation;
    this.loop(generation).catch(e=>{this.error=String(e);this.onChange();});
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
        try { await this.audio.play(); }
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
    this.audio.pause();this.playing=false;this.audio.removeAttribute('src');
    this.index=Math.max(0,Math.min(this.job.chunks.length-1,this.index+delta));this.onChange();
  }
  async stop(cancel=true) {
    this.generation++;this.audio.pause();this.audio.removeAttribute('src');
    this.playing=false;this.paused=false;
    if(this.objectUrl){URL.revokeObjectURL(this.objectUrl);this.objectUrl='';}
    if(cancel && this.job)await this.api(`/api/jobs/${this.job.id}/cancel`,'POST');
    this.job=null;this.onChange();
  }
}
