'use strict';

const $ = id => document.getElementById(id);
const W = 1920, H = 1080, STORAGE = 'aura-thumbnail-project-v1';
const canvas = $('thumbnail-canvas'), ctx = canvas.getContext('2d');
const defaults = {zoom:1,panX:0,panY:0,color:'#FF0022',noText:false,mainTitle:'AURA',mainSize:155,mainY:865,upperTitle:'',upperSize:54,upperY:765,showInfinity:true,infinitySymbol:'∞',infinitySize:112,infinityY:710,subtitle:'1 HOUR OF AURA SONGS 2026',subtitleSize:30,subtitleY:955,brand:'majelpi',duration:'60:00',year:'2026',hudLeft1:'1 HOUR OF',hudLeft2:'VIRAL PHONK',hudLeft3:'MIX PLAYLIST',hudRight1:'VIRAL PHONK',hudRight2:'MIX',hudVertical:'AURA • PHONK • 2026 • PLAYLIST',glow:72,grunge:62,tint:15,brightness:100,contrast:118,distressed:true};
let settings = {...defaults}, sourceImage = null, sourceUrl = null, borderCanvas = null, borderIntensity = -1;

function readSaved() {
  try { settings={...defaults,...JSON.parse(localStorage.getItem(STORAGE)||'{}')}; }
  catch (_) { settings={...defaults}; }
  for(const [key,id] of Object.entries({zoom:'image-zoom',panX:'image-pan-x',panY:'image-pan-y',color:'theme-color',mainTitle:'main-title',mainSize:'main-size',mainY:'main-y',upperTitle:'upper-title',upperSize:'upper-size',upperY:'upper-y',infinitySymbol:'infinity-symbol',infinitySize:'infinity-size',infinityY:'infinity-y',subtitle:'subtitle',subtitleSize:'subtitle-size',subtitleY:'subtitle-y',brand:'channel-brand',duration:'duration-badge',year:'year-label',hudLeft1:'hud-left-1',hudLeft2:'hud-left-2',hudLeft3:'hud-left-3',hudRight1:'hud-right-1',hudRight2:'hud-right-2',hudVertical:'hud-vertical',glow:'glow-intensity',grunge:'grunge-intensity',tint:'tint-intensity',brightness:'brightness',contrast:'contrast'})){
    const node=$(id);if(node)node.value=settings[key]??defaults[key];
  }
  if($('show-infinity'))$('show-infinity').checked=settings.showInfinity!==false;
  $('distressed-type').checked=Boolean(settings.distressed);$('no-text').checked=Boolean(settings.noText);
}
function save() { try { localStorage.setItem(STORAGE,JSON.stringify(settings)); } catch (_) {} }
function rgb(hex) { const n=parseInt(hex.slice(1),16);return [(n>>16)&255,(n>>8)&255,n&255]; }
function rgba(hex,a) { const [r,g,b]=rgb(hex);return `rgba(${r},${g},${b},${a})`; }
function seeded(seed) { let n=seed>>>0;return ()=>{n=(n*1664525+1013904223)>>>0;return n/4294967296;}; }
function textWithTracking(context,text,x,y,spacing) {
  if('letterSpacing' in context){context.letterSpacing=spacing+'px';context.textAlign='center';context.strokeText(text,x,y);context.fillText(text,x,y);context.letterSpacing='0px';return;}
  const chars=[...text], widths=chars.map(char=>context.measureText(char).width), total=widths.reduce((a,b)=>a+b,0)+spacing*Math.max(0,chars.length-1);
  let cursor=x-total/2;context.textAlign='left';chars.forEach((char,i)=>{context.strokeText(char,cursor,y);context.fillText(char,cursor,y);cursor+=widths[i]+spacing;});
}
function drawCover() {
  if(!sourceImage)return;
  const scale=Math.max(W/sourceImage.width,H/sourceImage.height)*Number(settings.zoom);
  const width=sourceImage.width*scale,height=sourceImage.height*scale;
  const x=(W-width)/2+Number(settings.panX)/100*(width-W)/2;
  const y=(H-height)/2+Number(settings.panY)/100*(height-H)/2;
  ctx.save();ctx.filter=`brightness(${settings.brightness}%) contrast(${settings.contrast}%)`;
  ctx.drawImage(sourceImage,x,y,width,height);ctx.restore();
  const tint=Number(settings.tint)/100;
  if(tint>0){ctx.save();ctx.globalCompositeOperation='soft-light';const g=ctx.createRadialGradient(W/2,H/2,80,W/2,H/2,Math.max(W,H)*.72);g.addColorStop(0,rgba(settings.color,0));g.addColorStop(.55,rgba(settings.color,.05*tint));g.addColorStop(1,rgba(settings.color,.62*tint));ctx.fillStyle=g;ctx.fillRect(0,0,W,H);ctx.restore();}
}
function drawVignette() {
  const radial=ctx.createRadialGradient(W/2,H/2,120,W/2,H/2,Math.max(W,H)*.72);
  radial.addColorStop(0,'rgba(0,0,0,0)');radial.addColorStop(.55,'rgba(0,0,0,.13)');radial.addColorStop(1,'rgba(0,0,0,.85)');
  ctx.fillStyle=radial;ctx.fillRect(0,0,W,H);
  const bottom=ctx.createLinearGradient(0,650,0,H);bottom.addColorStop(0,'rgba(0,0,0,0)');bottom.addColorStop(1,'rgba(0,0,0,.92)');ctx.fillStyle=bottom;ctx.fillRect(0,650,W,H-650);
}
function makeBorder() {
  const amount=Number(settings.grunge);if(borderCanvas&&borderIntensity===amount)return borderCanvas;
  borderIntensity=amount;borderCanvas=document.createElement('canvas');borderCanvas.width=W;borderCanvas.height=H;
  if(amount<=0)return borderCanvas;
  const b=borderCanvas.getContext('2d'),rnd=seeded(2847901),strength=amount/100,thickness=18+Math.round(17*strength);
  b.save();b.lineJoin='round';
  b.strokeStyle=`rgba(241,242,236,${.34*strength})`;b.lineWidth=thickness;b.strokeRect(thickness/2,thickness/2,W-thickness,H-thickness);
  b.strokeStyle=`rgba(0,0,0,${.62*strength})`;b.lineWidth=thickness*.42;b.strokeRect(thickness*.72,thickness*.72,W-thickness*1.44,H-thickness*1.44);
  const count=Math.round(850+2650*strength);
  for(let i=0;i<count;i++){
    const edge=Math.floor(rnd()*4),t=rnd(),depth=Math.pow(rnd(),1.45)*(17+35*strength),size=1+rnd()*(1.5+3.3*strength),white=rnd()>.37;
    let x,y,w,h;
    if(edge===0){x=t*W;y=depth;w=size*(.5+rnd()*1.7);h=size*(.6+rnd()*1.8);}
    else if(edge===1){x=t*W;y=H-depth;w=size*(.5+rnd()*1.7);h=size*(.6+rnd()*1.8);}
    else if(edge===2){x=depth;y=t*H;w=size*(.6+rnd()*1.8);h=size*(.5+rnd()*1.7);}
    else{x=W-depth;y=t*H;w=size*(.6+rnd()*1.8);h=size*(.5+rnd()*1.7);}
    b.fillStyle=white?`rgba(246,246,239,${(.18+rnd()*.72)*strength})`:`rgba(0,0,0,${(.25+rnd()*.7)*strength})`;b.fillRect(x,y,w,h);
  }
  const scratches=Math.round(140+310*strength);
  for(let i=0;i<scratches;i++){
    const edge=Math.floor(rnd()*4),t=rnd(),len=5+rnd()*48*strength,offset=(rnd()-.5)*thickness*1.5;
    b.strokeStyle=rnd()>.5?`rgba(255,255,255,${.13*strength})`:`rgba(0,0,0,${.4*strength})`;b.lineWidth=.5+rnd()*2.2;b.beginPath();
    if(edge===0||edge===1){const y=edge===0?Math.max(0,offset):H-Math.max(0,offset);b.moveTo(t*W,y);b.lineTo(Math.min(W,t*W+len),y+(rnd()-.5)*8);}
    else{const x=edge===2?Math.max(0,offset):W-Math.max(0,offset);b.moveTo(x,t*H);b.lineTo(x+(rnd()-.5)*8,Math.min(H,t*H+len));}b.stroke();
  }
  b.restore();return borderCanvas;
}
function drawBorder(){if(Number(settings.grunge)>0)ctx.drawImage(makeBorder(),0,0);else makeBorder();}
function glowText(text,x,y,font,color,size,blur,maxWidth,tracking=0){
  if(!text)return;
  let fitted=size;ctx.save();ctx.textAlign='center';ctx.textBaseline='middle';
  const length=[...text].length;
  while(fitted>16){ctx.font=font.replace('{size}',fitted+'px');if(ctx.measureText(text).width+tracking*Math.max(0,length-1)<=maxWidth)break;fitted--;}
  ctx.font=font.replace('{size}',fitted+'px');ctx.fillStyle=color;ctx.strokeStyle='rgba(0,0,0,.88)';ctx.lineJoin='round';ctx.lineWidth=Math.max(1.5,fitted*.055);
  ctx.shadowColor='#000';ctx.shadowBlur=5;if(tracking)textWithTracking(ctx,text,x,y,tracking);else{ctx.strokeText(text,x,y,maxWidth||undefined);ctx.fillText(text,x,y,maxWidth||undefined);}
  ctx.shadowColor=settings.color;ctx.shadowBlur=blur*(Number(settings.glow)/72);if(tracking)textWithTracking(ctx,text,x,y,tracking);else{ctx.strokeText(text,x,y,maxWidth||undefined);ctx.fillText(text,x,y,maxWidth||undefined);}ctx.restore();
}
function drawHeroTitle(text,y,size,maxWidth){
  if(!text)return;
  const layer=document.createElement('canvas');layer.width=maxWidth;layer.height=245;const t=layer.getContext('2d');
  while(size>64){t.font=`900 ${size}px Anton,Impact,'Arial Narrow',sans-serif`;if(t.measureText(text).width<=maxWidth-80)break;size--;}
  t.font=`900 ${size}px Anton,Impact,'Arial Narrow',sans-serif`;t.textAlign='center';t.textBaseline='middle';t.fillStyle='#fff';t.shadowColor=settings.color;
  const glow=Number(settings.glow)/100;t.shadowBlur=60*glow;t.fillText(text,maxWidth/2,122,maxWidth-80);t.shadowBlur=30*glow;t.fillText(text,maxWidth/2,122,maxWidth-80);t.shadowBlur=0;t.fillText(text,maxWidth/2,122,maxWidth-80);
  if(settings.distressed){const r=seeded(78413+text.length*177);t.globalCompositeOperation='destination-out';const n=Math.round(35+85*glow);for(let i=0;i<n;i++){const x=30+r()*(maxWidth-60),yy=44+r()*156,w=.5+r()*5,h=.5+r()*2.2;t.fillStyle=`rgba(0,0,0,${.45+r()*.55})`;t.fillRect(x,yy,w,h);}}
  ctx.drawImage(layer,(W-maxWidth)/2,y-122);
}
function drawInfinity(symbol,y,size){
  if(!symbol)return;
  ctx.save();ctx.textAlign='center';ctx.textBaseline='middle';
  ctx.font=`bold ${size}px Georgia,Montserrat,Arial,sans-serif`;
  ctx.lineJoin='round';ctx.shadowColor=settings.color;
  ctx.shadowBlur=35*(Number(settings.glow)/72);
  ctx.strokeStyle='#fff';ctx.lineWidth=Math.max(1.5,Math.round(size*0.02));
  ctx.strokeText(symbol,W/2,y,1500);
  ctx.fillStyle='#fff';ctx.fillText(symbol,W/2,y,1500);
  ctx.restore();
}
function crosshair(x,y,align='center'){
  ctx.save();ctx.strokeStyle='rgba(255,255,255,.8)';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x-9,y);ctx.lineTo(x+9,y);ctx.moveTo(x,y-9);ctx.lineTo(x,y+9);ctx.stroke();ctx.restore();
}
function globe(x,y){
  ctx.save();ctx.strokeStyle='rgba(255,255,255,.88)';ctx.lineWidth=1.6;ctx.beginPath();ctx.arc(x,y,11,0,Math.PI*2);ctx.stroke();
  ctx.beginPath();ctx.ellipse(x,y,4.2,11,0,0,Math.PI*2);ctx.moveTo(x-10.5,y);ctx.ellipse(x,y,10.5,4,0,0,Math.PI*2);ctx.stroke();ctx.restore();
}
function sparkle(x,y,size){
  ctx.save();ctx.fillStyle='rgba(255,255,255,.95)';ctx.shadowColor=settings.color;ctx.shadowBlur=10;ctx.beginPath();ctx.moveTo(x,y-size);ctx.quadraticCurveTo(x+2,y-2,x+size,y);ctx.quadraticCurveTo(x+2,y+2,x,y+size);ctx.quadraticCurveTo(x-2,y+2,x-size,y);ctx.quadraticCurveTo(x-2,y-2,x,y-size);ctx.fill();ctx.restore();
}
function drawHud(){
  ctx.save();ctx.fillStyle='rgba(255,255,255,.98)';ctx.shadowColor='#000';ctx.shadowBlur=9;ctx.textAlign='left';ctx.textBaseline='top';ctx.font='800 42px Montserrat,Arial,sans-serif';ctx.fillText(settings.duration||'60:00',58,48);
  ctx.font='700 18px Montserrat,Arial,sans-serif';ctx.fillText(settings.hudLeft1||'',58,104,700);ctx.fillText(settings.hudLeft2||'',58,129,700);ctx.fillText(settings.hudLeft3||'',58,154,700);ctx.restore();
  globe(58,208);sparkle(58,260,14);
  const rnd=seeded(5512);ctx.save();ctx.fillStyle='rgba(255,255,255,.96)';let y=302;while(y<410){const h=2+rnd()*4.2,w=7+rnd()*17;ctx.fillRect(58-w/2,y,w,h);y+=4+rnd()*4.3;}
  ctx.translate(83,414);ctx.rotate(-Math.PI/2);ctx.font='700 12px monospace';ctx.textAlign='left';ctx.textBaseline='middle';ctx.fillText(settings.hudVertical||'',0,0,430);ctx.restore();
  crosshair(58,1015);
  ctx.save();ctx.fillStyle='rgba(255,255,255,.98)';ctx.shadowColor='#000';ctx.shadowBlur=9;ctx.textAlign='right';ctx.textBaseline='top';ctx.font='800 42px Montserrat,Arial,sans-serif';ctx.fillText(settings.year||'2026',1862,48);ctx.font='700 18px Montserrat,Arial,sans-serif';ctx.fillText(settings.hudRight1||'',1862,104,700);ctx.fillText(settings.hudRight2||'',1862,129,700);ctx.restore();crosshair(1862,179);
}
function drawBrandAndHero(){
  glowText(settings.brand||'majelpi',W/2,62,'800 {size} Cinzel,Georgia,serif','#fff',42,8,W-160,2);
  const hasUpper=Boolean(settings.upperTitle&&settings.upperTitle.trim());
  const showInf=settings.showInfinity!==false;
  const rawSymbol=settings.infinitySymbol!==undefined?settings.infinitySymbol:'∞';
  const symbol=(rawSymbol||'').trim();
  if(showInf&&symbol){
    const infSize=Number(settings.infinitySize)||112;
    const defaultY=hasUpper?Number(settings.upperY)-Number(settings.upperSize)-20:710;
    const infY=Number(settings.infinityY)||defaultY;
    drawInfinity(symbol,infY,infSize);
  }
  if(hasUpper)glowText(settings.upperTitle.trim().toUpperCase(),W/2,Number(settings.upperY),'900 {size} Montserrat,Arial,sans-serif','#fff',Number(settings.upperSize),22,1560,1);
  const text=settings.mainTitle.trim().toUpperCase();
  drawHeroTitle(text,Number(settings.mainY),Number(settings.mainSize),1780);
  const subtitle=settings.subtitle.trim().toUpperCase();if(subtitle){
    const requested=Number(settings.subtitleSize);let fitted=requested;ctx.save();
    while(fitted>16){ctx.font=`700 ${fitted}px Montserrat,Arial,sans-serif`;if(ctx.measureText(subtitle).width+5*Math.max(0,[...subtitle].length-1)<=1450)break;fitted--;}
    ctx.font=`700 ${fitted}px Montserrat,Arial,sans-serif`;const width=ctx.measureText(subtitle).width+5*Math.max(0,[...subtitle].length-1);const gap=24;const lineY=Number(settings.subtitleY);
    ctx.strokeStyle=settings.color;ctx.lineWidth=3;ctx.shadowColor=settings.color;ctx.shadowBlur=Number(settings.glow)/100*18;ctx.beginPath();ctx.moveTo(W/2-width/2-gap-95,lineY);ctx.lineTo(W/2-width/2-gap,lineY);ctx.moveTo(W/2+width/2+gap,lineY);ctx.lineTo(W/2+width/2+gap+95,lineY);ctx.stroke();ctx.restore();
    glowText(subtitle,W/2,lineY,'700 {size} Montserrat,Arial,sans-serif','#fff',fitted,12,1540,5);
  }
}
function render(){
  ctx.clearRect(0,0,W,H);
  if(!sourceImage){const g=ctx.createLinearGradient(0,0,W,H);g.addColorStop(0,'#11161a');g.addColorStop(1,'#07090b');ctx.fillStyle=g;ctx.fillRect(0,0,W,H);return;}
  drawCover();if(!settings.noText){drawVignette();drawBorder();drawHud();drawBrandAndHero();}
}
function updateOutputs(){
  const rangeIds={zoom:'image-zoom',panX:'image-pan-x',panY:'image-pan-y',mainSize:'main-size',mainY:'main-y',upperSize:'upper-size',upperY:'upper-y',infinitySize:'infinity-size',infinityY:'infinity-y',subtitleSize:'subtitle-size',subtitleY:'subtitle-y',glow:'glow-intensity',grunge:'grunge-intensity',tint:'tint-intensity',brightness:'brightness',contrast:'contrast'};
  for(const [key,id] of Object.entries(rangeIds)){
    const node=$(id);if(node)node.value=settings[key];
  }
  $('image-zoom-value').textContent=Number(settings.zoom).toFixed(2)+'×';$('image-pan-x-value').textContent=settings.panX;$('image-pan-y-value').textContent=settings.panY;
  $('main-size-value').textContent=settings.mainSize+' px';$('main-y-value').textContent=settings.mainY+' px';$('upper-size-value').textContent=settings.upperSize+' px';$('upper-y-value').textContent=settings.upperY+' px';
  if($('infinity-size-value'))$('infinity-size-value').textContent=settings.infinitySize+' px';
  if($('infinity-y-value'))$('infinity-y-value').textContent=settings.infinityY+' px';
  $('subtitle-size-value').textContent=settings.subtitleSize+' px';$('subtitle-y-value').textContent=settings.subtitleY+' px';
  $('glow-intensity-value').textContent=settings.glow+'%';$('grunge-intensity-value').textContent=settings.grunge+'%';$('tint-intensity-value').textContent=settings.tint+'%';$('brightness-value').textContent=settings.brightness+'%';$('contrast-value').textContent=settings.contrast+'%';$('theme-color-value').textContent=settings.color.toUpperCase();
}
function toggleInfinityUI(){
  const enabled=settings.showInfinity!==false;
  const row=$('infinity-input-row'),blk=$('infinity-adj-block');
  if(row){row.style.opacity=enabled?'1':'0.35';row.style.pointerEvents=enabled?'auto':'none';}
  if(blk){blk.style.opacity=enabled?'1':'0.35';blk.style.pointerEvents=enabled?'auto':'none';}
}
function bindSettings(){
  const fields={zoom:'image-zoom',panX:'image-pan-x',panY:'image-pan-y',color:'theme-color',mainTitle:'main-title',mainSize:'main-size',mainY:'main-y',upperTitle:'upper-title',upperSize:'upper-size',upperY:'upper-y',infinitySymbol:'infinity-symbol',infinitySize:'infinity-size',infinityY:'infinity-y',subtitle:'subtitle',subtitleSize:'subtitle-size',subtitleY:'subtitle-y',brand:'channel-brand',duration:'duration-badge',year:'year-label',hudLeft1:'hud-left-1',hudLeft2:'hud-left-2',hudLeft3:'hud-left-3',hudRight1:'hud-right-1',hudRight2:'hud-right-2',hudVertical:'hud-vertical',glow:'glow-intensity',grunge:'grunge-intensity',tint:'tint-intensity',brightness:'brightness',contrast:'contrast'};
  for(const [key,id] of Object.entries(fields)){
    const node=$(id);
    if(node)node.addEventListener('input',()=>{const old=settings[key];settings[key]=node.type==='range'?Number(node.value):node.value;if(key==='grunge'&&old!==settings[key])borderCanvas=null;if(key==='color')document.querySelectorAll('.color-pill').forEach(item=>item.classList.toggle('active',item.dataset.color.toUpperCase()===settings.color.toUpperCase()));updateOutputs();save();render();});
  }
  if($('show-infinity')){
    $('show-infinity').addEventListener('change',()=>{
      settings.showInfinity=$('show-infinity').checked;
      toggleInfinityUI();
      save();render();
    });
  }
  if($('btn-reset-infinity')){
    $('btn-reset-infinity').addEventListener('click',()=>{
      const el=$('infinity-symbol');if(el)el.value='∞';
      settings.infinitySymbol='∞';
      save();render();
    });
  }
  $('distressed-type').addEventListener('change',()=>{settings.distressed=$('distressed-type').checked;save();render();});
  $('no-text').addEventListener('change',()=>{settings.noText=$('no-text').checked;save();render();setStatus(settings.noText?'Đang giữ ảnh thumbnail, đã ẩn toàn bộ chữ và HUD.':'Đã bật lại chữ và HUD.');});
  document.querySelectorAll('.color-pill').forEach(node=>node.addEventListener('click',()=>{$('theme-color').value=node.dataset.color;settings.color=node.dataset.color;document.querySelectorAll('.color-pill').forEach(item=>item.classList.toggle('active',item===node));updateOutputs();save();render();}));
}
async function useImage(file){
  if(!file)return;
  if(!['image/jpeg','image/png','image/webp'].includes(file.type)){setStatus('Chỉ nhận ảnh JPG, PNG hoặc WebP.',true);return;}
  if(file.size>30*1024*1024){setStatus('Ảnh vượt giới hạn 30 MB.',true);return;}
  try{
    const url=URL.createObjectURL(file),image=new Image();image.src=url;await image.decode();
    if(sourceUrl)URL.revokeObjectURL(sourceUrl);sourceUrl=url;sourceImage=image;$('file-name').textContent=file.name;$('replace-image').hidden=false;$('canvas-empty').hidden=true;$('download-png').disabled=false;$('send-to-video').disabled=false;setStatus('Ảnh đã sẵn sàng · '+image.naturalWidth+' × '+image.naturalHeight);render();
  }catch(_){setStatus('Không đọc được ảnh này. Hãy chọn một ảnh khác.',true);}
}
function setStatus(message,error=false){const node=$('action-status');node.textContent=message;node.classList.toggle('error',error);}
function canvasBlob(){return new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(new Error('Không tạo được ảnh PNG.')),'image/png'));}
async function downloadPng(){
  try{const blob=await canvasBlob(),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;const base=(settings.noText?'Thumbnail-anh-goc':(settings.mainTitle||'Aura-Thumbnail')).trim().replace(/[^\p{L}\p{N}-]+/gu,'-').replace(/^-|-$/g,'');link.download=base+'-1920x1080.png';link.click();setTimeout(()=>URL.revokeObjectURL(url),3000);setStatus(settings.noText?'Đã tải PNG chỉ có ảnh thumbnail, không chữ.':'Đã tải PNG 1920 × 1080 xuống máy.');}
  catch(error){setStatus(error.message,true);}
}
async function sendToVideo(){
  const button=$('send-to-video');button.disabled=true;button.textContent='Đang gửi thumbnail…';setStatus('Đang nạp ảnh vào Video Studio…');
  try{
    const blob=await canvasBlob(),filename=(settings.mainTitle||'Aura-Thumbnail').trim().replace(/[^\p{L}\p{N}-]+/gu,'-').replace(/^-|-$/g,'')+'-Aura.png';
    const response=await fetch('/api/uploads?name='+encodeURIComponent(filename),{method:'PUT',headers:{'Content-Type':'image/png'},body:blob});
    const data=await response.json().catch(()=>({}));if(!response.ok)throw new Error(data.detail||'Không gửi được ảnh sang Video Studio.');
    let project={};try{project=JSON.parse(localStorage.getItem('aura-studio-project-v1')||'{}');}catch(_){}
    project.image_id=data.id;project.settings={...(project.settings||{}),image_mode:'ready',color:settings.color.toUpperCase(),techno_color:settings.color.toUpperCase()};project.job_id=null;project.heading_version=4;
    localStorage.setItem('aura-studio-project-v1',JSON.stringify(project));setStatus('Đã chuyển ảnh. Đang mở Video Studio…');window.location.assign('/');
  }catch(error){button.disabled=false;button.innerHTML='Dùng trong Video Studio <span>→</span>';setStatus(error.message,true);}
}
function start(){
  readSaved();updateOutputs();bindSettings();toggleInfinityUI();render();
  const input=$('background-file'),drop=$('background-drop');drop.addEventListener('click',()=>input.click());$('replace-image').addEventListener('click',()=>input.click());input.addEventListener('change',()=>{const file=input.files[0];input.value='';useImage(file);});
  for(const event of ['dragenter','dragover'])drop.addEventListener(event,e=>{e.preventDefault();drop.classList.add('dragging');});
  for(const event of ['dragleave','drop'])drop.addEventListener(event,e=>{e.preventDefault();drop.classList.remove('dragging');});drop.addEventListener('drop',e=>useImage(e.dataTransfer.files[0]));
  $('download-png').addEventListener('click',downloadPng);$('send-to-video').addEventListener('click',sendToVideo);
  Promise.all([document.fonts.load('900 155px Anton'),document.fonts.load('800 42px Cinzel'),document.fonts.load('700 22px Montserrat')]).then(()=>{$('font-status').textContent='Montserrat · Anton · Cinzel';render();}).catch(()=>{$('font-status').textContent='Font dự phòng đang dùng';render();});
}
start();
