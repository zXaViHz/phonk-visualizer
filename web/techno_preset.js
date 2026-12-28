'use strict';

const getVeedCore = () =>
  (typeof VeedStylesCore !== 'undefined' && VeedStylesCore) ||
  (typeof window !== 'undefined' && window.VeedStylesCore) ||
  (typeof globalThis !== 'undefined' && globalThis.VeedStylesCore) ||
  null;
const getVeedBars = () =>
  (typeof VeedBarsStyles !== 'undefined' && VeedBarsStyles) ||
  (typeof window !== 'undefined' && window.VeedBarsStyles) ||
  (typeof globalThis !== 'undefined' && globalThis.VeedBarsStyles) ||
  null;
const getVeedWave = () =>
  (typeof VeedWaveStyles !== 'undefined' && VeedWaveStyles) ||
  (typeof window !== 'undefined' && window.VeedWaveStyles) ||
  (typeof globalThis !== 'undefined' && globalThis.VeedWaveStyles) ||
  null;

class TechnoVisualizerPreset {
  constructor() {
    this.kickPulse = 0;
    this.prevKickEnergy = 0;
    this.lastBeatTime = -1000;
    this.mixSpectrum = null;
    this.currentEffect = null;
    this.auraEnergy = new Float64Array(3);
    this.smoothedBars = new Float32Array(28);
    this.bottomBars = new Float32Array(32);
    this.veedBuffers = this.createVeedBuffers();
    this.veedBars = this.veedBuffers.smoothed;
    this.frameCount = 0;
    this.lastBeatStyle = null;
    this.kickAverage = 0;
    this.lastRenderTime = null;
    this.particles = Array.from({length:40},(_,i)=>this.createParticle(i));
  }

  createVeedBuffers() {
    const core = getVeedCore();
    if (core && typeof core.createVeedBuffers === 'function') return core.createVeedBuffers();
    return {smoothed: new Float32Array(96), peaks: new Float32Array(96), history: [], phase: 0};
  }

  hasActiveTail() {
    if(this.usingCyberFrame)return false;
    if (this.currentEffect === "aura_wave" && this.auraEnergy.some(v => v > .0005)) return true;
    if (this.kickPulse > 0.0005) return true;
    for (let i = 0; i < this.bottomBars.length; i++) if (this.bottomBars[i] > 0.0005) return true;
    for (let i = 0; i < this.smoothedBars.length; i++) if (this.smoothedBars[i] > 0.0005) return true;
    const b = this.veedBuffers;
    if (b) {
      if (b.smoothed) for (let i = 0; i < b.smoothed.length; i++) if (b.smoothed[i] > 0.0005) return true;
      if (b.peaks) for (let i = 0; i < b.peaks.length; i++) if (b.peaks[i] > 0.0005) return true;
      if (b.history && b.history.length) {
        for (const frame of b.history) {
          if (frame) for (let i = 0; i < frame.length; i++) if (frame[i] > 0.0005) return true;
        }
      }
    }
    return false;
  }

  createParticle(index) {
    let seed=(index+1)*0x9e3779b1>>>0;
    const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296;};
    return {x:random(),y:random(),radius:1.5+random()*4.5,speedY:.00004+random()*.00012,
      speedX:(random()-.5)*.00006,alpha:.2+random()*.5};
  }

  reset() {
    this.auraEnergy.fill(0);
    this.kickPulse=0;this.prevKickEnergy=0;this.lastBeatTime=-1000;this.currentEffect=null;this.smoothedBars.fill(0);this.bottomBars.fill(0);this.veedBuffers=this.createVeedBuffers();this.veedBars=this.veedBuffers.smoothed;this.frameCount=0;this.lastBeatStyle=null;this.kickAverage=0;this.lastRenderTime=null;this.kickHistory=[];this.lastAnchorElapsed=null;this.lastAnchorPerf=null;this.mixSpectrum?.reset();
  }

  resolveValues48(freqData, bandValues) {
    if (bandValues) return bandValues;
    const out = new Float32Array(48);
    if (!freqData || !freqData.length) return out;
    const maxBin = Math.max(1, freqData.length - 4);
    for (let i = 0; i < 48; i++) {
      const bin = 2 + Math.round(Math.pow(i / 47, 1.55) * maxBin);
      out[i] = Math.max(0, ((freqData[bin] || 0) / 255 - 0.20) / 0.80);
    }
    return out;
  }

  estimateRmsFromFreq(freqData) {
    if (!freqData || !freqData.length) return 0;
    let sum = 0;
    const n = Math.min(256, freqData.length);
    for (let i = 0; i < n; i++) {
      const v = (freqData[i] || 0) / 255;
      sum += v * v;
    }
    return Math.sqrt(sum / n);
  }

  drawAuraWave(ctx,width,height,analysis,dt,t,sensitivity,strength) {
    const bands=[[20,95],[95,200],[1200,6500]];
    bands.forEach(([low,high],i)=>{
      let power=0;
      if(analysis){
        const hz=analysis.sampleRate/2048;
        for(let k=Math.ceil(low/hz);k<Math.ceil(high/hz);k++) power+=(analysis.magnitudes[k]||0)**2;
      }
      const target=Math.min(1,3*sensitivity*Math.sqrt(power));
      this.auraEnergy[i]+=(target-this.auraEnergy[i])*(1-(target > this.auraEnergy[i] ? .6 : .79)**(30*dt));
    });
    const [sub,punch,high]=this.auraEnergy, phase=.035*Math.sin(t*1.65);
    const base=Math.max(4,height*.006);
    for(const front of [false,true]){
      ctx.fillStyle=front?'#ffffff':'#050508';
      ctx.beginPath();
      ctx.moveTo(0,height);
      for(let i=0;i<480;i++){
        const u=i/479, amp=height*.20*strength/(1.25*(1+.16*punch))*Math.sin(Math.PI*u)**.82;
        const macro=front
          ? .28+.72*Math.exp(-(((u-.45-phase)/.19)**2))+.065*Math.cos(4.2*Math.PI*u+t*.6)
          : .22+.80*Math.exp(-(((u-.74-phase)/.15)**2))+.72*Math.exp(-(((u-.23+phase)/.12)**2));
        const kick=front?.20*Math.max(0,Math.cos(4.8*Math.PI*u-.5)):.24*Math.max(0,Math.sin(5.2*Math.PI*u+.8));
        const ripple=front?high*.045*Math.sin(22*Math.PI*u+t*9):0;
        const h=Math.min(height*.44+2,Math.max(1,base*(front ? .75 : 1)+amp*(sub*macro+punch*kick+ripple)));
        ctx.lineTo(u*width,height-h);
      }
      ctx.lineTo(width,height);
      ctx.closePath();
      ctx.fill();
    }
  }

  selectEffect(effect) {
    if(effect!==this.currentEffect){
      this.auraEnergy.fill(0);
      this.currentEffect=effect;
    }
  }

  render(ctx,canvas,freqData,bgMedia,options={}) {
    const width=canvas.width,height=canvas.height,text=(options.text||'TECHNO MIX').trim().toUpperCase();
    const accent=options.accent||'#39FF14';
    const effect=options.effect||'pulse';
    const profile=({aura_wave:{shake:.3,zoom:.025,flash:.02,ghost:0},pulse:{shake:1,zoom:.09,flash:.18,ghost:.08},glitch:{shake:1.35,zoom:.075,flash:.12,ghost:.2},dream:{shake:.45,zoom:.045,flash:.08,ghost:.1},strobe:{shake:.85,zoom:.085,flash:.55,ghost:.04},cyber:{shake:1.25,zoom:.095,flash:.32,ghost:.15}})[effect]||{shake:1,zoom:.09,flash:.18,ghost:.08};
    const channels=accent.match(/[\da-f]{2}/gi)?.map(value=>parseInt(value,16))||[57,255,20];
    const tint=(amount)=>`rgb(${channels.map(value=>Math.round(value+(255-value)*amount)).join(',')})`;
    const bounce=Math.max(.5,Math.min(2,Number(options.bounceIntensity)||1));
    const sensitivity=Math.max(.5,Math.min(2,Number(options.sensitivity)||1));
    const fps=Math.max(1,Number(options.fps)||30);
    const deterministic=!options.live&&options.elapsed!==undefined;
    const frameIndex=options.frameIndex!==undefined?Math.max(0,Math.trunc(options.frameIndex)):(deterministic?Math.max(0,Math.floor(options.elapsed*fps+1e-7)):this.frameCount);
    let mediaSeconds=options.elapsed!==undefined?options.elapsed:(frameIndex/fps);
    if(options.live&&options.elapsed!==undefined){
      if(this.lastAnchorElapsed!==options.elapsed){
        this.lastAnchorElapsed=options.elapsed;
        this.lastAnchorPerf=performance.now();
      }
      const perfDelta=Math.max(0,Math.min(.25,(performance.now()-(this.lastAnchorPerf||performance.now()))/1000));
      mediaSeconds=options.elapsed+perfDelta;
    }
    const now=deterministic?frameIndex*1000/fps:mediaSeconds*1000;
    if(this.lastRenderTime!==null&&now<this.lastRenderTime)this.reset();
    this.selectEffect(effect);
    const dt=this.lastRenderTime!==null?Math.max(.001,Math.min(.1,(now-this.lastRenderTime)/1000)):1/fps;
    this.lastRenderTime=now;
    this.frameCount=deterministic?frameIndex+1:this.frameCount+1;
    let energy=0;
    for(let i=2;i<=8;i++)energy+=options.analysis?(options.analysis.magnitudes[i]||0)**2:10**(((freqData?.[i]||0)/255*70-100)/10);
    const kickEnergy=Math.min(1,Math.sqrt(energy)*3);
    let baselineKick=this.prevKickEnergy;
    if(options.live){
      if(!this.kickHistory)this.kickHistory=[];
      this.kickHistory.push({t:now,val:kickEnergy});
      while(this.kickHistory.length>1&&(now-this.kickHistory[0].t)>40){
        this.kickHistory.shift();
      }
      baselineKick=this.kickHistory[0].val;
    }
    const rise=kickEnergy-baselineKick;
    const minIntervalMs=(Math.max(2,Math.round(fps*0.065))*1000/fps)-0.5;
    const transientThreshold=Math.max(0.024,this.kickAverage*0.12);
    const isTransient=(rise>transientThreshold&&kickEnergy>0.035);
    const isHighBeat=(kickEnergy>Math.max(0.12,this.kickAverage*1.10)&&rise>0.008);
    const isPeakImpact=(kickEnergy>Math.max(0.24,this.kickAverage*1.28));
    const onset=(now-this.lastBeatTime)>=minIntervalMs&&(isTransient||isHighBeat||isPeakImpact);
    this.kickPulse*=Math.exp(-dt/(effect==='dream'?.16:.095));
    if(onset){
      this.lastBeatTime=now;
      this.kickPulse=Math.min(1,(.68+kickEnergy*.72)*bounce);
    }else if(kickEnergy>0.18){
      this.kickPulse=Math.max(this.kickPulse,Math.min(0.65,(kickEnergy-0.12)*1.25*bounce));
    }
    this.kickAverage+=(kickEnergy-this.kickAverage)*(1-Math.exp(-dt/.35));
    this.prevKickEnergy=kickEnergy;
    this.usingCyberFrame=Boolean(options.cyberFrame);
    if(options.cyberFrame)this.kickPulse=options.cyberFrame[0];
    const shake=Math.max(0,Number(options.shakeIntensity??.65));
    const motion=this.kickPulse*shake*profile.shake;
    const mix=effect==='mix'||options.mode==='techno_mix';
    const beatStyle=options.beatStyle||'classic';
    const bottomBeat=mix||beatStyle!=='classic';
    let bandValues=null;
    if(effect!=='aura_wave'&&bottomBeat&&options.analysis){
      if(!this.mixSpectrum)this.mixSpectrum=new AuraSpectrum(options.analysis.sampleRate,fps,false);
      this.mixSpectrum.fps=fps;
      bandValues=this.mixSpectrum.update(options.analysis.magnitudes,options.analysis.rms,1);
    }

    ctx.save();ctx.clearRect(0,0,width,height);
    if(options.layers){
      // The layers are generated using the exporter's own FFmpeg color and
      // scaling filters. No extra CSS saturation, tilt or unrelated clock.
      ctx.drawImage(options.layers.rest,0,0,width,height);
      const peak=options.layers.peak,seconds=mediaSeconds,offset=options.layers.shake_px;
      // FFmpeg rounds the crop then aligns it to the YUV420 chroma grid.
      const crop=value=>effect==='cyber' || options.cyberFrame ? (Math.round(value)&~1) : Math.trunc(value);
      const x=Math.max(0,Math.min(peak.width-width,crop((peak.width-width)/2+offset*Math.sin(seconds*37))));
      const y=Math.max(0,Math.min(peak.height-height,crop((peak.height-height)/2+offset*Math.sin(seconds*43))));
      ctx.save();ctx.globalAlpha=Math.round(this.kickPulse*255)/255;
      ctx.drawImage(peak,x,y,width,height,0,0,width,height);ctx.restore();
    }else if(bgMedia){
      const scale=1.025+this.kickPulse*(mix?.13:profile.zoom)*shake;
      const shakeX=Math.sin(mediaSeconds*37)*motion*(mix?32:18),shakeY=Math.cos(mediaSeconds*43)*motion*(mix?22:12);
      const tilt=Math.sin(mediaSeconds*31)*motion*.006;
      ctx.save();ctx.translate(width/2+shakeX,height/2+shakeY);ctx.rotate(tilt);ctx.scale(scale,scale);
      const tonal=effect==='dream'?'hue-rotate(18deg) saturate(145%)':effect==='glitch'?'hue-rotate(5deg) saturate(135%)':effect==='cyber'?'hue-rotate(345deg) saturate(140%) contrast(110%)':'';
      ctx.filter=`${tonal} brightness(${100+Math.round(this.kickPulse*(18+profile.flash*26))}%) contrast(${106+Math.round(this.kickPulse*18)}%) saturate(${110+Math.round(this.kickPulse*28)}%)`;
      ctx.drawImage(bgMedia,-width/2,-height/2,width,height);ctx.restore();
      if(this.kickPulse>.12&&profile.ghost>.08){
        ctx.save();ctx.globalAlpha=this.kickPulse*profile.ghost;ctx.filter=`hue-rotate(${effect==='glitch'?72:28}deg) saturate(175%) contrast(115%)`;
        ctx.translate(width/2+shakeX+7*profile.shake,height/2+shakeY-3);ctx.rotate(tilt);ctx.scale(scale,scale);
        ctx.drawImage(bgMedia,-width/2,-height/2,width,height);ctx.restore();
      }
      if(effect==='glitch'||effect==='strobe'||effect==='cyber'){
        const scanY=(now*.18)%height;ctx.save();ctx.globalAlpha=this.kickPulse*(effect==='strobe'?.4:.22);ctx.fillStyle=effect==='strobe'?'#FFFFFF':(effect==='cyber'?'#00E5FF':accent);
        ctx.shadowColor=effect==='cyber'?'#00E5FF':accent;ctx.shadowBlur=24;ctx.fillRect(0,scanY,width,Math.max(3,height*.004));ctx.restore();
      }
    }else{ctx.fillStyle='#050a05';ctx.fillRect(0,0,width,height);}

    if(effect==='aura_wave' && !mix){
      this.drawAuraWave(ctx,width,height,options.analysis,options.live===false&&!options.analysis?1/fps:dt,
                        mediaSeconds,sensitivity,options.strength??1.25);
      ctx.restore();
      return;
    }
    if(bottomBeat){
      const core=getVeedCore();
      const rawStyle=beatStyle==='classic'?'blocks':beatStyle;
      const style=core?core.normalizeBeatStyle(rawStyle,effect):(rawStyle==='veed_bars'?'veed_formation_thin_aligned':rawStyle);
      const isVeed=core?core.isVeedStyle(style):style.startsWith('veed_');
      if(isVeed&&core){
        if(this.lastBeatStyle!==style){
          this.veedBuffers=this.createVeedBuffers();
          this.veedBars=this.veedBuffers.smoothed;
          this.lastBeatStyle=style;
        }
        const values48=this.resolveValues48(freqData,bandValues);
        const rms=options.analysis?options.analysis.rms:this.estimateRmsFromFreq(freqData);
        const geom=core.overlayGeometryForStyle(style,width,height,effect);
        const hudRect={x:geom.hudX,y:geom.hudY,w:geom.hudW,h:geom.hudH};
        const palette=core.deriveVeedPalette(accent);
        const frameState={
          values48,
          cyberBars:options.cyberFrame?.slice(1),
          kickPulse:this.kickPulse,
          rms,
          bounce,
          sensitivity,
          accentHex:accent,
          palette,
          width,
          height,
          hudRect,
          frameIndex,
          fps,
          dt,
          buffers:this.veedBuffers,
        };
        ctx.save();
        ctx.shadowBlur=0;
        const barsMod=getVeedBars();
        const waveMod=getVeedWave();
        if(barsMod&&typeof barsMod.renderVeedBarStyle==='function'&&core.VEED_BAR_STYLE_IDS.includes(style)){
          barsMod.renderVeedBarStyle(ctx,style,frameState);
        }else if(waveMod&&typeof waveMod.renderVeedWaveStyle==='function'&&core.VEED_WAVE_STYLE_IDS.includes(style)){
          waveMod.renderVeedWaveStyle(ctx,style,frameState);
        }else{
          core.renderVeedStyle(ctx,style,frameState);
        }
        ctx.restore();
        if(effect==='cyber')this.drawCyberHud(ctx,width,height,this.kickPulse,now,style!=='veed_formation_thin_aligned');
        ctx.restore();
        return;
      }
      this.lastBeatStyle=style;
      this.drawBottomBeat(ctx,width,height,freqData,style,accent,sensitivity,dt,bandValues,bounce,fps,options.cyberFrame);
      if(effect==='cyber')this.drawCyberHud(ctx,width,height,this.kickPulse,now);
      ctx.restore();return;
    }
    ctx.save();
    for(let i=0;i<this.particles.length;i++){
      const p=options.cyberFrame?this.createParticle(i):this.particles[i];
      if(options.cyberFrame){
        const wrap=v=>((v+.05)%1.1+1.1)%1.1-.05;
        p.x=wrap(p.x+p.speedX*frameIndex*30/fps);p.y=wrap(p.y-p.speedY*frameIndex*30/fps);
      }else{
        const speed=1+this.kickPulse*3.5;p.y-=p.speedY*speed;p.x+=p.speedX*speed;
        if(p.y<-.05)p.y=1.05;if(p.x<-.05)p.x=1.05;if(p.x>1.05)p.x=-.05;
      }
      ctx.beginPath();ctx.arc(p.x*width,p.y*height,p.radius*(1+this.kickPulse*.3),0,Math.PI*2);
      ctx.fillStyle=effect==='cyber'?(i%2===0?'#FF007F':'#00E5FF'):accent;ctx.globalAlpha=Math.min(.9,p.alpha*(.7+this.kickPulse*.5));ctx.shadowColor=effect==='cyber'?'#00E5FF':accent;ctx.shadowBlur=12;ctx.fill();
    }
    ctx.restore();ctx.globalAlpha=1;

    const centerX=width/2,centerY=height*.76,hudScale=1+this.kickPulse*.065;
    const hudX=Math.sin(now*.047)*motion*12,hudY=Math.cos(now*.061)*motion*8;
    ctx.save();ctx.translate(centerX+hudX,centerY+hudY);ctx.rotate(Math.sin(now*.035)*this.kickPulse*.003);ctx.scale(hudScale,hudScale);
    let fontSize=Math.round(width*.052);ctx.textAlign='center';ctx.textBaseline='middle';
    const setFont=()=>{ctx.font=`900 ${fontSize}px Orbitron,Montserrat,'Arial Black',sans-serif`;if('letterSpacing' in ctx)ctx.letterSpacing=`${Math.round(fontSize*.1)}px`;};
    setFont();while(ctx.measureText(text).width>width*.84&&fontSize>18){fontSize-=2;setFont();}
    const textWidth=ctx.measureText(text).width||width*.48,numBars=56;
    const spectrumWidth=Math.min(width*.78,textWidth*1.12),step=spectrumWidth/numBars;
    const barWidth=Math.max(2.5,step*.58),maxHeight=fontSize*.86,topY=-fontSize*.78,bottomY=fontSize*.78;
    const topGradient=ctx.createLinearGradient(0,topY-maxHeight,0,topY);
    topGradient.addColorStop(0,tint(.45));topGradient.addColorStop(.55,tint(.18));topGradient.addColorStop(1,accent);
    const bottomGradient=ctx.createLinearGradient(0,bottomY,0,bottomY+maxHeight);
    bottomGradient.addColorStop(0,accent);bottomGradient.addColorStop(.45,tint(.18));bottomGradient.addColorStop(1,tint(.45));
    const drawBar=(x,baseline,h,direction)=>{
      const extent=Math.max(4,h);ctx.fillStyle=direction<0?topGradient:bottomGradient;ctx.beginPath();
      ctx.roundRect(x,direction<0?baseline-extent:baseline-extent*.18,barWidth,extent*1.18,2);ctx.fill();
    };
    ctx.save();ctx.shadowColor=accent;ctx.shadowBlur=10+this.kickPulse*18;
    for(let i=0;i<28;i++){
      const bin=2+Math.round(Math.pow((27-i)/27,1.7)*Math.max(1,(freqData?.length||2)-3));
      const raw=Math.min(1,(freqData?.[bin]||0)/255*sensitivity*1.4);
      this.smoothedBars[i]=this.smoothedBars[i]*.56+raw*.44;
      const extent=options.cyberFrame ? options.cyberFrame[i+1]*maxHeight :
        Math.min(maxHeight,Math.pow(this.smoothedBars[i],.88)*(1+this.kickPulse*.24)*maxHeight);
      for(const mirror of [i,55-i]){
        const x=-spectrumWidth/2+mirror*step;
        drawBar(x,topY,extent,-1);
        drawBar(x,bottomY,extent,1);
      }
    }
    ctx.restore();
    ctx.shadowColor=accent;ctx.shadowBlur=28+this.kickPulse*35;ctx.fillStyle=accent;ctx.fillText(text,0,0);
    ctx.shadowColor=accent;ctx.shadowBlur=8;ctx.strokeStyle=tint(.48);ctx.lineWidth=2;ctx.strokeText(text,0,0);
    ctx.shadowColor=accent;ctx.shadowBlur=3;ctx.fillStyle=tint(.25);ctx.fillText(text,0,0);
    if(effect==='cyber')this.drawCyberHud(ctx,width,height,this.kickPulse,now);
    ctx.restore();ctx.restore();
  }

  drawCyberHud(ctx, width, height, pulse, now, lightning = true) {
    const s = Math.min(width / 1920, height / 1080);
    const wLine = Math.max(1, Math.round(2 * s));
    const wBold = Math.max(2, Math.round(3 * s));
    const aCyan = Math.min(1, 0.65 + pulse * 0.35);
    const aPink = Math.min(1, 0.65 + pulse * 0.35);
    const aWhite = Math.min(1, 0.75 + pulse * 0.25);
    ctx.save();
    const yTop = Math.round(50 * s);
    ctx.lineWidth = wLine;
    ctx.strokeStyle = `rgba(0, 229, 255, ${aCyan})`;
    ctx.beginPath();
    ctx.moveTo(Math.round(55 * s), yTop + Math.round(45 * s));
    ctx.lineTo(Math.round(55 * s), yTop);
    ctx.lineTo(Math.round(145 * s), yTop);
    ctx.stroke();

    ctx.lineWidth = wBold;
    ctx.strokeStyle = `rgba(255, 255, 255, ${aWhite})`;
    ctx.beginPath();
    ctx.moveTo(Math.round(155 * s), yTop);
    ctx.lineTo(Math.round(180 * s), yTop);
    ctx.stroke();

    const cx = Math.round(195 * s), cy = yTop + Math.round(35 * s), d = Math.round(10 * s);
    ctx.lineWidth = wLine;
    ctx.beginPath();
    ctx.moveTo(cx, cy - d); ctx.lineTo(cx + d, cy); ctx.lineTo(cx, cy + d); ctx.lineTo(cx - d, cy); ctx.closePath();
    ctx.stroke();

    ctx.lineWidth = wBold;
    ctx.beginPath();
    ctx.moveTo(width - Math.round(180 * s), yTop);
    ctx.lineTo(width - Math.round(65 * s), yTop);
    ctx.stroke();

    ctx.lineWidth = wLine;
    ctx.strokeStyle = `rgba(0, 229, 255, ${aCyan})`;
    ctx.beginPath();
    ctx.moveTo(width - Math.round(65 * s), yTop);
    ctx.lineTo(width - Math.round(65 * s), yTop + Math.round(45 * s));
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(width - Math.round(210 * s), yTop);
    ctx.lineTo(width - Math.round(190 * s), yTop);
    ctx.stroke();

    const yBot = height > 300 ? height - Math.round(175 * s) : height - Math.round(45 * s);
    ctx.lineWidth = wBold;
    ctx.strokeStyle = `rgba(255, 255, 255, ${aWhite})`;
    ctx.beginPath();
    ctx.moveTo(Math.round(40 * s), yBot);
    ctx.lineTo(Math.round(140 * s), yBot);
    ctx.stroke();

    ctx.lineWidth = wLine;
    ctx.strokeStyle = `rgba(255, 0, 128, ${aPink})`;
    ctx.beginPath();
    ctx.moveTo(Math.round(140 * s), yBot);
    ctx.lineTo(Math.round(140 * s), yBot + Math.round(28 * s));
    ctx.stroke();

    ctx.lineWidth = wBold;
    ctx.strokeStyle = `rgba(255, 255, 255, ${aWhite})`;
    ctx.beginPath();
    ctx.moveTo(width - Math.round(210 * s), yBot);
    ctx.lineTo(width - Math.round(110 * s), yBot);
    ctx.stroke();

    ctx.lineWidth = wLine;
    ctx.strokeStyle = `rgba(0, 229, 255, ${aCyan})`;
    ctx.beginPath();
    ctx.moveTo(width - Math.round(110 * s), yBot);
    ctx.lineTo(width - Math.round(110 * s), yBot + Math.round(28 * s));
    ctx.stroke();

    const mx = width - Math.round(140 * s), my = yBot - Math.round(14 * s), sz = Math.round(7 * s);
    ctx.strokeStyle = `rgba(255, 255, 255, ${aWhite})`;
    ctx.beginPath();
    ctx.moveTo(mx - sz, my - sz); ctx.lineTo(mx + sz, my + sz);
    ctx.moveTo(mx - sz, my + sz); ctx.lineTo(mx + sz, my - sz);
    ctx.stroke();

    if (lightning && pulse > 0.06) {
      const step = Math.floor(now / 70 + 1e-7);
      const rand = (seed) => {
        let x = Math.sin(seed) * 10000;
        return x - Math.floor(x);
      };
      const drawBolt = (x0, y0, x1, y1, color, glowColor, seed) => {
        let pts = [[x0, y0], [x1, y1]];
        let displace = 45 * s;
        for (let iter = 0; iter < 3; iter++) {
          const next = [pts[0]];
          for (let i = 0; i < pts.length - 1; i++) {
            const [ax, ay] = pts[i], [bx, by] = pts[i + 1];
            const dx = bx - ax, dy = by - ay;
            const dist = Math.hypot(dx, dy);
            const nx = dist > 0 ? -dy / dist : 0;
            const ny = dist > 0 ? dx / dist : 1;
            const offset = (rand(seed + iter * 17 + i * 3) - 0.5) * displace;
            next.push([(ax + bx) / 2 + nx * offset, (ay + by) / 2 + ny * offset]);
            next.push([bx, by]);
          }
          pts = next;
          displace *= 0.55;
        }
        ctx.save();
        ctx.beginPath();
        pts.forEach(([px, py], i) => (i ? ctx.lineTo(px, py) : ctx.moveTo(px, py)));
        ctx.strokeStyle = glowColor;
        ctx.lineWidth = Math.max(2, Math.round(4 * s));
        ctx.stroke();
        ctx.strokeStyle = color;
        ctx.lineWidth = Math.max(1, Math.round(2 * s));
        ctx.stroke();
        ctx.restore();
      };
      drawBolt(Math.round(75 * s), 0, Math.round(270 * s), Math.round(250 * s),
               `rgba(255, 190, 225, ${Math.min(1, pulse * 0.95)})`,
               `rgba(255, 0, 128, ${Math.min(0.8, pulse * 0.7)})`, step * 101);
      drawBolt(width - Math.round(100 * s), 0, width - Math.round(310 * s), Math.round(270 * s),
               `rgba(210, 250, 255, ${Math.min(1, pulse * 0.95)})`,
               `rgba(0, 229, 255, ${Math.min(0.8, pulse * 0.7)})`, step * 202);
    }
    ctx.restore();
  }

  drawBottomBeat(ctx,width,height,freqData,style,accent,sensitivity,dt=1/30,bandValues=null,bounce=1,fps=30,cyberFrame=null) {
    const isMirror=style==='mirror';
    const resScale=height<=120?1:height/1080;
    const count=64,step=width/count,maxHeight=height*(height<=120?.25:.10),base=height-(height<=120?3:Math.max(2,Math.round(3*resScale)));
    const amplitudes=[];
    const BAND_INDICES=[2,2,3,4,5,6,7,8,9,10,12,13,14,16,17,19,20,22,24,25,27,29,30,32,34,36,37,39,41,43,45,47];
    for(let i=0;i<32;i++){
      if(cyberFrame){this.bottomBars[i]=cyberFrame[i+1];amplitudes.push(this.bottomBars[i]);continue;}
      const bin=2+Math.round(Math.pow(i/31,1.35)*Math.max(1,(freqData?.length||2)-3));
      const raw=bandValues?Math.min(1,bandValues[BAND_INDICES[i]]*sensitivity):Math.min(1,Math.max(0,((freqData?.[bin]||0)/255-.25)/.75)*sensitivity);
      const perceptual=Math.pow(Math.max(0,Math.min(1,raw)),isMirror?1.12:0.95);
      const centerCurve=Math.cos(i/31*Math.PI*0.5)*(1.0-(isMirror?0.35:0.25)*(i/31));
      const beatMult=(isMirror?0.56:0.58)+this.kickPulse*(0.44*centerCurve+0.14)*bounce;
      const transientKick=this.kickPulse*((isMirror?0.12:0.15)*centerCurve*bounce);
      const val=perceptual*beatMult+transientKick;
      const knee=0.75;
      const excess=Math.max(0,val-knee);
      const denom=0.35+0.25*bounce;
      const target=Math.min(1,Math.max(0,val>knee?knee+(1-knee)*Math.tanh(excess/denom):val));
      const previous=this.bottomBars[i];
      const attackFactor=0.03;
      const decayFactor=isMirror?0.68:0.58;
      const coefficient=1-Math.pow(target>previous?attackFactor:decayFactor,dt*30);
      this.bottomBars[i]=previous+(target-previous)*coefficient;
      if(this.bottomBars[i]<0.0005)this.bottomBars[i]=0;
      amplitudes.push(this.bottomBars[i]);
    }
    const heights=Array.from({length:count},(_,i)=>Math.max(3,amplitudes[i<32?31-i:i-32]*maxHeight));
    const lineW=height<=120?3:Math.max(1,Math.round(3*resScale));
    const gap=height<=120?3:Math.max(1,Math.round(3*resScale));
    const margin=Math.max(1,Math.round(2*width/1920));
    ctx.save();ctx.fillStyle=accent;ctx.strokeStyle=accent;ctx.lineWidth=lineW;ctx.shadowColor=accent;ctx.shadowBlur=0;
    if(style!=='wave'&&style!=='cyber_wave')ctx.globalAlpha=240/255;
    if(style==='wave'){
      ctx.beginPath();heights.forEach((h,i)=>{const x=(i+.5)*step,y=base-h;i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();
    }else if(style==='cyber_wave'){
      const smoothP = new Float32Array(32);
      const b = this.bottomBars;
      for (let i = 0; i < 32; i++) {
        const p0 = i >= 2 ? b[i - 2] : b[0];
        const p1 = i >= 1 ? b[i - 1] : b[0];
        const p2 = b[i];
        const p3 = i + 1 < 32 ? b[i + 1] : b[31];
        const p4 = i + 2 < 32 ? b[i + 2] : b[31];
        smoothP[i] = p0 * 0.06 + p1 * 0.24 + p2 * 0.40 + p3 * 0.24 + p4 * 0.06;
      }
      const frameIdx = Math.floor(this.lastRenderTime * fps / 1000 + 1e-7);
      const drift = Math.sin(frameIdx * (2 * Math.PI / (fps * 2.5))) * 0.08;
      const smoothC = new Float32Array(32);
      for (let i = 0; i < 32; i++) {
        smoothC[i] = smoothP[(i - 3 + 32) % 32] * (0.85 + drift);
      }
      const interp = 192;
      const xs = new Float32Array(interp);
      const curveP = new Float32Array(interp);
      const curveC = new Float32Array(interp);
      const maxHw = height * 0.38;
      for (let ci = 0; ci < interp; ci++) {
        const x = (ci / (interp - 1)) * width;
        xs[ci] = x;
        const idx = (ci / (interp - 1)) * 31;
        const i0 = Math.floor(idx);
        const i1 = Math.min(31, i0 + 1);
        const mu = (1 - Math.cos((idx - i0) * Math.PI)) * 0.5;
        const valP = smoothP[i0] * (1 - mu) + smoothP[i1] * mu;
        const valC = smoothC[i0] * (1 - mu) + smoothC[i1] * mu;
        curveP[ci] = Math.max(8, Math.min(height - 8, valP * maxHw + 16));
        curveC[ci] = Math.max(6, Math.min(height - 8, valC * (maxHw * 0.88) + 12));
      }

      // 1. Back wave (Electric Cyan)
      ctx.beginPath();
      ctx.moveTo(0, height);
      for (let ci = 0; ci < interp; ci++) {
        ctx.lineTo(xs[ci], height - curveC[ci]);
      }
      ctx.lineTo(width, height);
      ctx.closePath();
      ctx.fillStyle = 'rgba(0, 229, 255, 0.76)';
      ctx.fill();

      // Back wave crest highlight
      ctx.beginPath();
      for (let ci = 0; ci < interp; ci++) {
        if (ci === 0) ctx.moveTo(xs[ci], height - curveC[ci]);
        else ctx.lineTo(xs[ci], height - curveC[ci]);
      }
      ctx.strokeStyle = 'rgba(120, 245, 255, 0.94)';
      ctx.lineWidth = Math.max(1, Math.round(2 * resScale));
      ctx.stroke();

      // 2. Front wave (Pink-to-Cyan horizontal gradient)
      ctx.beginPath();
      ctx.moveTo(0, height);
      for (let ci = 0; ci < interp; ci++) {
        ctx.lineTo(xs[ci], height - curveP[ci]);
      }
      ctx.lineTo(width, height);
      ctx.closePath();
      const waveGrad = ctx.createLinearGradient(0, 0, width, 0);
      waveGrad.addColorStop(0, 'rgba(255, 0, 128, 0.92)');
      waveGrad.addColorStop(0.5, 'rgba(180, 50, 220, 0.92)');
      waveGrad.addColorStop(1, 'rgba(13, 229, 255, 0.92)');
      ctx.fillStyle = waveGrad;
      ctx.fill();

      // Front wave crest line
      ctx.beginPath();
      for (let ci = 0; ci < interp; ci++) {
        if (ci === 0) ctx.moveTo(xs[ci], height - curveP[ci]);
        else ctx.lineTo(xs[ci], height - curveP[ci]);
      }
      const crestGrad = ctx.createLinearGradient(0, 0, width, 0);
      crestGrad.addColorStop(0, 'rgba(255, 160, 210, 1)');
      crestGrad.addColorStop(0.5, 'rgba(220, 180, 255, 1)');
      crestGrad.addColorStop(1, 'rgba(160, 245, 255, 1)');
      ctx.strokeStyle = crestGrad;
      ctx.lineWidth = Math.max(2, Math.round(3 * resScale));
      ctx.stroke();
    }else{
      const rectangle=(x,y,w,h,r=0)=>{
        if(r>0&&ctx.roundRect){
          ctx.beginPath();
          ctx.roundRect(x,y,w,h,r);
          ctx.fill();
        }else ctx.fillRect(x,y,w,h);
      };
      heights.forEach((h,i)=>{
        if(style==='blocks'){
          const x=i*step+margin,w=Math.max(2,step-2*margin);
          const unit=Math.max(5,Math.round(height*(height<=120?.022:.0088))),rows=Math.max(1,Math.ceil(h/unit));
          for(let j=0;j<rows;j++)rectangle(x,base-(j+1)*unit,w,unit-gap);
        }else if(style==='mirror'){
          const w=Math.max(2,Math.round(step-8));
          const x=i<32?Math.round(i*step+(step-w)/2):width-Math.round((63-i)*step+(step-w)/2)-w;
          const radius=Math.min(w/2,Math.max(1,h/2));
          const centerY=height*(height<=120?.85:.94);
          rectangle(x,centerY-h/2,w,h,radius);
        }else{
          const x=i*step+margin,w=Math.max(2,step-2*margin);
          rectangle(x,base-h,w,h);
        }
      });
    }
    ctx.restore();
  }
}

window.TechnoVisualizerPreset=TechnoVisualizerPreset;
