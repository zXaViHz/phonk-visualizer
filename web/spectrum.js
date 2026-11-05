/* The live preview uses the same loudness gate, band layout and attack/release
 * as reactive_spectrum.py. All motion comes from audio, never a moving phase. */
(function(root) {
  'use strict';
  class BeatSpectrum {
    constructor(sampleRate=44100, fps=30) {
      this.fps=fps;this.values=new Float32Array(48);this.ranges=[];
      for(let i=0;i<48;i++) {
        const low=35*Math.pow(Math.min(16000,sampleRate*.46)/35,i/48);
        const high=35*Math.pow(Math.min(16000,sampleRate*.46)/35,(i+1)/48);
        const start=Math.max(1,Math.round(low*2048/sampleRate));
        this.ranges.push([start,Math.min(1025,Math.max(start+1,Math.round(high*2048/sampleRate)))]);
      }
      this.bassEnd=Math.max(2,Math.round(180*2048/sampleRate));
    }
    reset(){this.values.fill(0);}
    update(magnitudes,rms,strength=1.25) {
      const shape=new Float32Array(48);
      for(let i=0;i<48;i++) {
        let energy=0;const [start,end]=this.ranges[i];
        for(let b=start;b<end;b++)energy+=(magnitudes[b]||0)**2;
        shape[i]=Math.pow(Math.min(1,Math.sqrt(energy)*2.4),.62);
      }
      let bass=0;for(let i=1;i<this.bassEnd;i++)bass+=(magnitudes[i]||0)**2;
      const kick=Math.min(1,Math.pow(Math.sqrt(bass)*1.7,.65));
      const volume=Math.min(1,Math.pow(Math.max(0,(rms-.0015)*3.4),.65));
      const weights=[.08,.22,.4,.22,.08];
      for(let i=0;i<48;i++) {
        let smooth=0;
        for(let j=0;j<5;j++)smooth+=shape[Math.min(47,Math.max(0,i+j-2))]*weights[j];
        const target=rms<.002?0:Math.min(1,(smooth*.72+kick*.28)*volume*strength);
        const rate=1-Math.pow(target > this.values[i] ? .10 : .68, 30/this.fps);
        this.values[i]+=(target-this.values[i])*rate;
        if(this.values[i]<.0005)this.values[i]=0;
      }
      return this.values;
    }
  }
  root.AuraSpectrum=BeatSpectrum;
  if(typeof module!=='undefined')module.exports=BeatSpectrum;
})(typeof globalThis!=='undefined'?globalThis:this);
