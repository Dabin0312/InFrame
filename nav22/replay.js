const $ = id => document.getElementById(id);
const legacyHashes = new Set(["#A", "#B", "#approach", "#approach-title", "#bbox", "#clock", "#cloud", "#coordinate", "#elapsed", "#end", "#film", "#floor", "#fw-map-title", "#fw-nav-title", "#goal-comparison", "#goal-legend", "#heading", "#hold", "#launch", "#live", "#live-goal", "#live-mode", "#live-record", "#live-state", "#map-help", "#mapping", "#method-title", "#observed", "#orbit", "#picked-position", "#policy-name", "#preset-heading", "#rate", "#real-clock", "#real-end", "#real-film", "#real-map", "#real-play", "#real-replay", "#real-seek", "#rerun", "#robot-eye", "#run", "#seek", "#show-real", "#show-sim", "#sim-replay", "#start-id", "#start-map", "#stop-review"]);
if (legacyHashes.has(location.hash)) location.replace('h4-project.html' + location.search + location.hash);
const labels = {turn_left:'좌회전', turn_right:'우회전', move_forward:'전진', look_up:'위 보기', look_down:'아래 보기', stop:'STOP'};
const captions = {
 target:'개발 주택 Y06 · 수정 정책은 25스텝에 0.67 m에서 첫 STOP을 선택했습니다.',
 empty:'같은 Y06에서 기기를 제거했습니다. 수정 정책은 500스텝 동안 STOP을 선택하지 않았습니다.',
 near:'개발 주택 Y03 · 수정 정책은 32스텝에 0.64 m에서 멈췄습니다. 이전 정책의 첫 STOP은 97스텝, 2.47 m였습니다.',
 transfer:'미사용 주택 Z02 · 커피 프레스가 152프레임에 보였지만 가장 가까운 거리는 2.68 m였습니다. 500스텝에서 시간 초과됐습니다.'
};
const select=$('run-select'), range=$('scrub'), button=$('play'), map=$('map-plane'), eye=$('rgb-plane');
const ctx=map.getContext('2d'), rgb=eye.getContext('2d'), images=new Map();
let runs=[],run=null,terrain=null,atlas=null,index=0,timer=null,epoch=0;
function image(url) {
 if(!images.has(url)) images.set(url,new Promise((resolve,reject)=>{const img=new Image();img.onload=()=>resolve(img);img.onerror=()=>{images.delete(url);reject(Error(url))};img.src=url}));
 return images.get(url);
}
function pause(){clearInterval(timer);timer=null;button.textContent='▶ 재생';button.setAttribute('aria-label','주행 재생')}
function paint(){
 if(!run||!terrain||!atlas)return;
 const t=run.steps[index],track=run.track,p=track[t],rect=map.getBoundingClientRect(),dpr=Math.min(devicePixelRatio||1,2);
 const W=Math.max(1,Math.round(rect.width*dpr)),H=Math.max(1,Math.round(rect.height*dpr));
 if(map.width!==W||map.height!==H){map.width=W;map.height=H}
 ctx.setTransform(dpr,0,0,dpr,0,0);const w=W/dpr,h=H/dpr;
 ctx.clearRect(0,0,w,h);
 const scale=Math.min(w*.94/run.size[0],h*.89/run.size[1]),offX=(w-run.size[0]*scale)/2,offY=(h-run.size[1]*scale)/2;
 ctx.drawImage(terrain,offX,offY,run.size[0]*scale,run.size[1]*scale);
 const pos=a=>[offX+a[0]*scale,offY+a[1]*scale], [x,y]=pos(p);
 ctx.beginPath();track.slice(0,t+1).forEach((a,i)=>{let [xx,yy]=pos(a);if(i)ctx.lineTo(xx,yy);else ctx.moveTo(xx,yy)});ctx.strokeStyle='#a8edce';ctx.lineWidth=2.7;ctx.lineJoin='round';ctx.stroke();
 const [sx,sy]=pos(track[0]);ctx.beginPath();ctx.arc(sx,sy,5,0,2*Math.PI);ctx.strokeStyle='#f5f5e9';ctx.lineWidth=2;ctx.stroke();
 if(run.goal){const [gx,gy]=pos(run.goal);ctx.save();ctx.translate(gx,gy);ctx.rotate(Math.PI/4);ctx.fillStyle='#f2b677';ctx.fillRect(-4,-4,8,8);ctx.restore()}
 ctx.save();ctx.translate(x,y);ctx.rotate(Math.atan2(p[3],p[2]));ctx.beginPath();ctx.moveTo(0,0);ctx.arc(0,0,25,-.44,.44);ctx.closePath();ctx.fillStyle='#b5efd53b';ctx.fill();ctx.beginPath();ctx.moveTo(7,0);ctx.lineTo(-4,-4);ctx.lineTo(-2,0);ctx.lineTo(-4,4);ctx.closePath();ctx.fillStyle='#c1ffda';ctx.strokeStyle='#0e2820';ctx.lineWidth=1;ctx.fill();ctx.stroke();ctx.restore();
 const [tw,th]=run.tile;rgb.drawImage(atlas,(index%run.cols)*tw,Math.floor(index/run.cols)*th,tw,th,0,0,eye.width,eye.height);
 range.value=String(index);range.setAttribute('aria-valuetext',t+'스텝');$('step').value=t+' / '+(track.length-1);
 $('step-action').textContent=t===track.length-1&&p[4]!=='stop'?'시간 초과':labels[p[4]];
}
function play(){if(!run)return;if(timer){pause();return}if(index===run.steps.length-1)index=0;paint();button.textContent='Ⅱ 일시정지';button.setAttribute('aria-label','주행 일시정지');timer=setInterval(()=>{index++;paint();if(index>=run.steps.length-1)pause()},200)}
async function selectRun(autoplay=false){
 const token=++epoch,chosen=runs.find(v=>v.slug===select.value);pause();range.disabled=button.disabled=true;
 $('step-action').textContent='불러오는 중';const base=new URL('./',import.meta.url);
 try{
  const [floor,frames]=await Promise.all([image(new URL(chosen.slug+'-floor.png',base).href),image(new URL(chosen.slug+'-rgb.webp',base).href)]);
  if(token!==epoch)return;
  const mask=document.createElement('canvas');[mask.width,mask.height]=chosen.size;const m=mask.getContext('2d');m.drawImage(floor,0,0);const px=m.getImageData(0,0,mask.width,mask.height);
  for(let i=0;i<px.data.length;i+=4){const v=px.data[i];px.data[i]=91;px.data[i+1]=131;px.data[i+2]=108;px.data[i+3]=Math.round(v*.7)}m.putImageData(px,0,0);
  run=chosen;terrain=mask;atlas=frames;index=0;range.max=String(run.steps.length-1);range.disabled=button.disabled=false;$('goal-key').hidden=!run.goal;$('run-caption').textContent=captions[run.slug]+' 지도와 전방 RGB는 같은 시점의 기록입니다.';paint();if(autoplay&&!document.hidden&&!matchMedia('(prefers-reduced-motion: reduce)').matches)play();
 }catch(e){if(token===epoch){$('step-action').textContent='불러오기 실패';$('run-caption').textContent='장면을 불러오지 못했습니다. 페이지를 새로고침해 주세요.'}}
}
button.addEventListener('click',play);range.addEventListener('input',()=>{pause();index=Number(range.value);paint()});select.addEventListener('change',()=>selectRun());new ResizeObserver(paint).observe(map);document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});new IntersectionObserver(entries=>{if(!entries[0].isIntersecting)pause()}).observe(map);
try{const response=await fetch(new URL('./replays.json',import.meta.url));if(!response.ok)throw Error();runs=await response.json();await selectRun(true)}catch(e){$('run-caption').textContent='주행 기록을 불러오지 못했습니다. 페이지를 새로고침해 주세요.'}
