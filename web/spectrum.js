/* The live preview uses the same loudness gate, band layout and attack/release
 * as reactive_spectrum.py. All motion comes from audio, never a moving phase. */
(function(root) {
  'use strict';
  class BeatSpectrum {
    constructor(sampleRate=44100, fps=30, transient=true) {
      this.transient=transient;
      this.fps=fps;this.values=new Float32Array(48);this.ranges=[];
      for(let i=0;i<48;i++) {
        const low=35*Math.pow(Math.min(16000,sampleRate*.46)/35,i/48);
        const high=35*Math.pow(Math.min(16000,sampleRate*.46)/35,(i+1)/48);
        const start=Math.max(1,Math.round(low*2048/sampleRate));
        this.ranges.push([start,Math.min(1025,Math.max(start+1,Math.round(high*2048/sampleRate)))]);
      }
      this.bassEnd=Math.max(2,Math.round(180*2048/sampleRate));
      this.kickPulse=0;this.kickAverage=0;this.previousBass=0;this.sinceBeat=1;
    }
    reset(){this.values.fill(0);this.kickPulse=0;this.kickAverage=0;this.previousBass=0;this.sinceBeat=1;}
    update(magnitudes,rms,strength=1.25) {
      const shape=new Float32Array(48);
      for(let i=0;i<48;i++) {
        let energy=0;const [start,end]=this.ranges[i];
        for(let b=start;b<end;b++)energy+=(magnitudes[b]||0)**2;
        shape[i]=Math.pow(Math.min(1,Math.sqrt(energy)*2.4),.62);
      }
      let bass=0;for(let i=1;i<this.bassEnd;i++)bass+=(magnitudes[i]||0)**2;
      bass=Math.sqrt(bass);
      const kick=Math.min(1,Math.pow(bass*1.7,.65));
      const dt=1/this.fps;
      this.sinceBeat+=dt;this.kickPulse*=Math.exp(-dt/.085);
      const onset=bass>.015&&this.sinceBeat>.17&&
        (bass-this.previousBass>Math.max(.012,this.kickAverage*.12)||bass>Math.max(.035,this.kickAverage*1.45));
      if(onset){this.kickPulse=Math.min(1,bass*2.4);this.sinceBeat=0;}
      this.kickAverage+=(bass-this.kickAverage)*(1-Math.exp(-dt/.35));this.previousBass=bass;
      const volume=Math.min(1,Math.pow(Math.max(0,(rms-.0015)*3.4),.65));
      const weights=[.08,.22,.4,.22,.08];
      for(let i=0;i<48;i++) {
        let smooth=0;
        for(let j=0;j<5;j++)smooth+=shape[Math.min(47,Math.max(0,i+j-2))]*weights[j];
        const target=rms<.002?0:Math.min(1,(this.transient?(smooth*(.72+this.kickPulse*.5)+kick*(.08+this.kickPulse*.35)):(smooth*.72+kick*.28))*volume*strength);
        const rate=1-Math.pow(target > this.values[i] ? .10 : (this.transient?.45:.68), 30/this.fps);
        this.values[i]+=(target-this.values[i])*rate;
        if(this.values[i]<.0005)this.values[i]=0;
      }
      return this.values;
    }
  }
  // Match the renderer's 2048-sample Hann FFT, rather than the Web Audio
  // analyser's Blackman window and logarithmic byte bins.
  BeatSpectrum.analyzePCM=function(samples,sampleRate=44100) {
    const n=2048,re=new Float64Array(n),im=new Float64Array(n);
    let sum=0,rms=0;const hop=Math.min(n,Math.round(sampleRate/30));
    for(let i=0;i<n;i++){
      const w=Math.fround(.5-.5*Math.cos(2*Math.PI*i/(n-1)));sum+=w;
      re[i]=Math.fround((samples[i]||0)*w);
      if(i>=n-hop)rms+=(samples[i]||0)**2;
    }
    for(let i=1,j=0;i<n;i++){
      let bit=n>>1;for(;j&bit;bit>>=1)j^=bit;j^=bit;
      if(i<j){const temp=re[i];re[i]=re[j];re[j]=temp;}
    }
    for(let len=2;len<=n;len<<=1){
      const angle=-2*Math.PI/len,wr=Math.cos(angle),wi=Math.sin(angle);
      for(let start=0;start<n;start+=len){
        let ar=1,ai=0;
        for(let j=0;j<len/2;j++){
          const a=start+j,b=a+len/2,br=re[b]*ar-im[b]*ai,bi=re[b]*ai+im[b]*ar;
          re[b]=re[a]-br;im[b]=im[a]-bi;re[a]+=br;im[a]+=bi;
          const next=ar*wr-ai*wi;ai=ar*wi+ai*wr;ar=next;
        }
      }
    }
    const magnitudes=new Float64Array(n/2+1);
    for(let i=0;i<magnitudes.length;i++)magnitudes[i]=Math.hypot(re[i],im[i])*2/sum;
    return {magnitudes,rms:Math.sqrt(rms/hop),sampleRate};
  };
  root.AuraSpectrum=BeatSpectrum;
  if(typeof module!=='undefined')module.exports=BeatSpectrum;
})(typeof globalThis!=='undefined'?globalThis:this);
