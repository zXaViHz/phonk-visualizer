'use strict';

class TechnoVisualizerPreset {
  constructor() {
    this.kickPulse = 0;
    this.prevKickEnergy = 0;
    this.lastBeatTime = 0;
    this.currentEffect = null;
    this.smoothedBars = new Float32Array(28);
    this.bottomBars = new Float32Array(32);
    this.kickAverage = 0;
    this.lastRenderTime = 0;
    this.particles = Array.from({length:40},(_,i)=>this.createParticle(i));
  }

  createParticle(index) {
    let seed=(index+1)*0x9e3779b1>>>0;
    const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296;};
    return {x:random(),y:random(),radius:1.5+random()*4.5,speedY:.00004+random()*.00012,
      speedX:(random()-.5)*.00006,alpha:.2+random()*.5};
  }

  reset() {
    this.kickPulse=0;this.prevKickEnergy=0;this.lastBeatTime=0;this.currentEffect=null;this.smoothedBars.fill(0);this.bottomBars.fill(0);this.kickAverage=0;this.lastRenderTime=0;
  }

  selectEffect(effect) {
    if(effect!==this.currentEffect)this.currentEffect=effect;
  }

  render(ctx,canvas,freqData,bgMedia,options={}) {
    const width=canvas.width,height=canvas.height,text=(options.text||'TECHNO MIX').trim().toUpperCase();
    const accent=options.accent||'#39FF14';
    const effect=options.effect||'pulse';
    const profile=({pulse:{shake:1,zoom:.09,flash:.18,ghost:.08},glitch:{shake:1.35,zoom:.075,flash:.12,ghost:.2},dream:{shake:.45,zoom:.045,flash:.08,ghost:.1},strobe:{shake:.85,zoom:.085,flash:.55,ghost:.04}})[effect]||{shake:1,zoom:.09,flash:.18,ghost:.08};
    const channels=accent.match(/[\da-f]{2}/gi)?.map(value=>parseInt(value,16))||[57,255,20];
    const tint=(amount)=>`rgb(${channels.map(value=>Math.round(value+(255-value)*amount)).join(',')})`;
    const bounce=Math.max(.5,Math.min(2,Number(options.bounceIntensity)||1));
    const sensitivity=Math.max(.5,Math.min(2,Number(options.sensitivity)||1));
    const now=performance.now();
    this.selectEffect(effect);
    const dt=this.lastRenderTime?Math.max(.001,Math.min(.1,(now-this.lastRenderTime)/1000)):1/30;
    this.lastRenderTime=now;
    let energy=0;
    for(let i=2;i<=8;i++)energy+=10**(((freqData?.[i]||0)/255*70-100)/10);
    const kickEnergy=Math.min(1,Math.sqrt(energy)*3);
    const rise=kickEnergy-this.prevKickEnergy;
    const onset=kickEnergy>.025&&now-this.lastBeatTime>170&&
      (rise>Math.max(.025,this.kickAverage*.12)||kickEnergy>Math.max(.06,this.kickAverage*1.45));
    this.kickPulse*=Math.exp(-dt/(effect==='dream'?.16:.095));
    if(onset){this.lastBeatTime=now;this.kickPulse=Math.min(1,(.65+kickEnergy*.8)*bounce);}
    this.kickAverage+=(kickEnergy-this.kickAverage)*(1-Math.exp(-dt/.35));
    this.prevKickEnergy=kickEnergy;
    const shake=Math.max(0,Number(options.shakeIntensity??.65));
    const motion=this.kickPulse*shake*profile.shake;
    const mix=effect==='mix';

    ctx.save();ctx.clearRect(0,0,width,height);
    if(bgMedia){
      const scale=1.025+this.kickPulse*(mix?.10:profile.zoom)*shake;
      const shakeX=Math.sin(now*.047)*motion*(mix?26:18),shakeY=Math.cos(now*.061)*motion*(mix?16:10);
      const tilt=Math.sin(now*.035)*motion*.006;
      ctx.save();ctx.translate(width/2+shakeX,height/2+shakeY);ctx.rotate(tilt);ctx.scale(scale,scale);
      const tonal=effect==='dream'?'hue-rotate(18deg) saturate(145%)':effect==='glitch'?'hue-rotate(5deg) saturate(135%)':'';
      ctx.filter=`${tonal} brightness(${100+Math.round(this.kickPulse*(18+profile.flash*26))}%) contrast(${106+Math.round(this.kickPulse*18)}%) saturate(${110+Math.round(this.kickPulse*28)}%)`;
      ctx.drawImage(bgMedia,-width/2,-height/2,width,height);ctx.restore();
      if(this.kickPulse>.12&&profile.ghost>.08){
        ctx.save();ctx.globalAlpha=this.kickPulse*profile.ghost;ctx.filter=`hue-rotate(${effect==='glitch'?72:28}deg) saturate(175%) contrast(115%)`;
        ctx.translate(width/2+shakeX+7*profile.shake,height/2+shakeY-3);ctx.rotate(tilt);ctx.scale(scale,scale);
        ctx.drawImage(bgMedia,-width/2,-height/2,width,height);ctx.restore();
      }
      if(effect==='glitch'||effect==='strobe'){
        const scanY=(now*.18)%height;ctx.save();ctx.globalAlpha=this.kickPulse*(effect==='strobe'?.4:.22);ctx.fillStyle=effect==='strobe'?'#FFFFFF':accent;
        ctx.shadowColor=accent;ctx.shadowBlur=24;ctx.fillRect(0,scanY,width,Math.max(3,height*.004));ctx.restore();
      }
    }else{ctx.fillStyle='#050a05';ctx.fillRect(0,0,width,height);}

    const beatStyle=options.beatStyle||'classic';
    if(mix||beatStyle!=='classic'){
      this.drawBottomBeat(ctx,width,height,freqData,beatStyle==='classic'?'blocks':beatStyle,accent,sensitivity,dt);
      ctx.restore();return;
    }
    ctx.save();
    for(const p of this.particles){
      const speed=1+this.kickPulse*3.5;p.y-=p.speedY*speed;p.x+=p.speedX*speed;
      if(p.y<-.05)p.y=1.05;if(p.x<-.05)p.x=1.05;if(p.x>1.05)p.x=-.05;
      ctx.beginPath();ctx.arc(p.x*width,p.y*height,p.radius*(1+this.kickPulse*.3),0,Math.PI*2);
      ctx.fillStyle=accent;ctx.globalAlpha=Math.min(.9,p.alpha*(.7+this.kickPulse*.5));ctx.shadowColor=accent;ctx.shadowBlur=12;ctx.fill();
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
      const extent=Math.min(maxHeight,Math.pow(this.smoothedBars[i],.88)*(1+this.kickPulse*.24)*maxHeight);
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
    ctx.restore();ctx.restore();
  }

  drawBottomBeat(ctx,width,height,freqData,style,accent,sensitivity,dt=1/30) {
    const count=64,step=width/count,maxHeight=height*.10,base=height-3;
    const amplitudes=[];
    for(let i=0;i<32;i++){
      const bin=2+Math.round(Math.pow(i/31,1.7)*Math.max(1,(freqData?.length||2)-3));
      const raw=Math.min(1,Math.max(0,((freqData?.[bin]||0)/255-.32)/.68)*sensitivity);
      const target=Math.min(1,raw**1.45*(.30+this.kickPulse*1.1)+this.kickPulse*.12);
      const previous=this.bottomBars[i],coefficient=1-(target>previous?.1:.45)**(dt*30);
      this.bottomBars[i]=previous+(target-previous)*coefficient;
      amplitudes.push(this.bottomBars[i]);
    }
    const heights=Array.from({length:count},(_,i)=>Math.max(3,amplitudes[i<32?31-i:i-32]*maxHeight));
    ctx.save();ctx.fillStyle=accent;ctx.strokeStyle=accent;ctx.lineWidth=3;ctx.shadowColor=accent;ctx.shadowBlur=8;
    if(style==='wave'){
      ctx.beginPath();heights.forEach((h,i)=>{const x=(i+.5)*step,y=base-h;i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();
    }else{
      heights.forEach((h,i)=>{
        const x=i*step+2,w=Math.max(2,step-4);
        if(style==='blocks'){
          const unit=Math.max(5,height*.0088),rows=Math.max(1,Math.ceil(h/unit));
          for(let j=0;j<rows;j++)ctx.fillRect(x,base-(j+1)*unit,w,unit-3);
        }else if(style==='mirror'){
          ctx.fillRect(x,height*.94-h/2,w,h);
        }else ctx.fillRect(x,base-h,w,h);
      });
    }
    ctx.restore();
  }
}

window.TechnoVisualizerPreset=TechnoVisualizerPreset;
