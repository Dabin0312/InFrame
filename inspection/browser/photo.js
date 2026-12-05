const el = id => document.getElementById(id);
const app = el('photo-app');
const views = el('photo-views');
const input = el('photo-file');
const labels = {inside:'표시 범위 안', outside:'표시 범위 밖', unreadable:'판독 보류'};
const ordinals = ['첫 사진', '두 번째 사진', '세 번째 사진'];
const samples = {
  campus: ['../dial-k356.jpg','한국해양대 · K356'],
  normal: ['sample-inside.jpg','정상 참조 기기'],
  covered: ['../castle-covered-last.jpg','Castle · 가린 계기']
};
const series = {
  cabin: [['cabin-first-9.20.jpg','벽걸이 · 9.20초'],['cabin-standard-10.50.jpg','벽걸이 · 10.50초'],['cabin-near-11.90.jpg','벽걸이 · 11.90초']],
  workshop: [['workshop-first-174.32.jpg','정비대 · 174.32초'],['workshop-standard-179.22.jpg','정비대 · 179.22초']]
};
const holds = {
  no_dial:'압력계 위치를 찾지 못했습니다.', multiple:'한 사진에 계기 후보가 여러 개 잡혔습니다.',
  small:'계기가 작아 바늘 끝을 구별하기 어렵습니다.', oblique:'계기가 비스듬해 눈금이 좁게 보입니다.',
  conflict:'바늘과 표시 띠의 상대 위치를 일관되게 읽기 어렵습니다.',
  unclear:'바늘 끝과 표시 띠를 함께 식별하기 어렵습니다.'
};
let records = [], sampleMode = '', fileMode = 'first', generation = 0, pending = null, worker;

function advice(result) {
  const q = result.quality || {};
  if (result.reason === 'multiple') return '한 대만 골라 계기와 같은 높이로 가까이 가세요. 렌즈를 계기 정면(약 0°)에 맞추고 원형 테두리 전체를 담아 주세요.';
  if (result.reason === 'oblique') return '옆에서 찍었다면 계기 바로 앞으로 이동하세요. 렌즈와 계기를 평행하게, 원형 테두리가 둥글게 보이도록 찍어 주세요.';
  if (['small','no_dial'].includes(result.reason)) return '소화기 위쪽 밸브와 같은 높이에서 계기 정면(약 0°)으로 가까이 가세요. 계기 테두리를 중앙에 크게 담고 바늘 끝에 초점을 맞추세요.';
  if (q.glare_side) {
    const bright = q.glare_side > 0 ? '오른쪽' : '왼쪽';
    const move = q.glare_side > 0 ? '왼쪽' : '오른쪽';
    return '계기 '+bright+'에 밝게 번진 부분이 있습니다. 카메라를 '+move+'으로 약 15–20° 옮겨 보세요. 반사가 줄고 바늘 끝과 녹색 띠가 함께 보일 때 찍어 주세요.';
  }
  if (result.state !== 'unreadable') return '같은 계기와 높이를 유지하고 좌우 한쪽으로 약 15° 옮기세요. 바늘 끝과 녹색 띠 양 끝을 모두 담아 주세요.';
  if (q.band < .2 && q.size) return '녹색 띠가 약하게 보입니다. 계기 높이에서 정면에 가깝게 다가간 뒤, 조명 반사가 띠를 벗어나도록 좌우로 약 15° 옮겨 찍으세요.';
  if (q.needle < .65 && q.size) return '바늘 끝이 흐립니다. 기울어진 카메라를 계기 정면으로 돌려 주세요. 플래시를 끄고 바늘 끝에 초점을 맞추세요.';
  return '계기 높이에서 약 15° 옆으로 옮겨 보세요. 반사가 남으면 반대쪽에서 바늘 끝과 녹색 띠가 함께 선명해지는 위치를 고르세요.';
}

function conclusion() {
  const states = records.map(r => r.result.state);
  const clear = states.filter(s => s !== 'unreadable');
  if (new Set(clear).size > 1) return ['conflict','재점검 필요','두 시점에서 바늘 위치를 다르게 읽었습니다. 근거 사진과 실제 압력계를 함께 확인해 주세요.'];
  if (clear.length >= 2) return clear[0] === 'inside'
    ? ['inside','압력 표시 범위 안','서로 다른 두 사진에서 바늘이 녹색 띠 안에 보입니다.']
    : ['outside','압력 이상 · 현장 확인 필요','서로 다른 두 사진에서 바늘이 녹색 띠를 벗어났습니다. 담당자가 해당 기기를 확인할 근거입니다.'];
  if (states.length === 1) return ['open','다른 시점에서 다시 촬영', clear.length ? '첫 사진을 읽었습니다. 다른 시점에서 같은 결과가 나오는지 확인하세요.' : '첫 사진을 보류했습니다. 아래 안내를 보고 같은 기기를 다시 찍어 주세요.'];
  const note = clear.length ? '표시 범위 '+(clear[0] === 'inside'?'안':'밖')+'을 한 시점에서만 읽었습니다.' : '두 시점에서 바늘과 표시 띠를 함께 확인하지 못했습니다.';
  return ['review','판정 보류 · 재확인 필요',note+(states.length < 3 ? ' 다른 위치에서 한 장 더 확인할 수 있습니다.' : ' 현장에서 압력계를 직접 확인해 주세요.')];
}

function renderSummary() {
  el('photo-empty').hidden = records.length > 0;
  el('photo-decision').hidden = !records.length;
  el('photo-follow').hidden = true;
  el('photo-pick').textContent = records.length ? '새 점검 시작' : '내 사진 선택';
  if (!records.length) return;
  const [state, title, note] = conclusion();
  el('photo-phase').textContent = records.length === 1 ? '첫 시점 판독' : '최종 점검 · 사진 '+records.length+'장';
  el('photo-result').textContent = title; el('photo-result').dataset.state = state;
  el('photo-hint').textContent = note;
  const follow = ['open','review'].includes(state) && records.length < 3;
  if (!follow) return;
  el('photo-follow').hidden = false;
  el('photo-next-title').textContent = '다음 촬영 위치';
  el('photo-guide').textContent = advice(records.at(-1).result);
  const next = el('photo-next');
  const singleExample = sampleMode && !series[sampleMode];
  next.hidden = Boolean(singleExample) || Boolean(series[sampleMode] && !series[sampleMode][records.length]);
  next.disabled = Boolean(pending);
  next.textContent = sampleMode ? '다음 실제 시점 보기' : '같은 소화기 사진 추가';
}

function createCanvas(width, height) {
  const canvas = document.createElement('canvas');
  canvas.width = width; canvas.height = height;
  return canvas;
}
function drawCard(record, index) {
  const {image, result, name} = record;
  const card = el('photo-view').content.firstElementChild.cloneNode(true);
  card.querySelector('.shot-label').textContent = ordinals[index];
  card.querySelector('.shot-name').textContent = name;
  const heading = card.querySelector('.shot-state');
  heading.textContent = labels[result.state]; heading.dataset.state = result.state;
  const text = result.registered ? '처음에는 보류했습니다. 다른 시점과 계기 위치를 맞춘 뒤, 이 사진에서 바늘 끝과 띠를 다시 읽었습니다.'
    : result.state === 'unreadable' ? holds[result.reason] || holds.unclear
    : result.state === 'inside' ? '바늘 끝이 녹색 띠 안에 보입니다.' : '바늘 끝이 녹색 띠 밖에 보입니다.';
  card.querySelector('.shot-note').textContent = text;
  const full = card.querySelector('.shot-image');
  full.width=image.width; full.height=image.height;
  const ctx=full.getContext('2d');
  ctx.drawImage(image,0,0);
  for (const [x,y,X,Y] of result.box ? [result.box] : result.boxes || []) {
    ctx.strokeStyle='#147367';ctx.lineWidth=Math.max(2,(X-x)*.012);
    ctx.strokeRect(x,y,X-x,Y-y);
  }
  if (result.box) {
    const [x,y,X,Y]=result.box, side=Math.min(X-x,Y-y);
    const p=result.points || [];
    if (p.length>=2) {
      ctx.strokeStyle='#ffb32f';ctx.lineWidth=Math.max(1.6,side*.014);
      ctx.beginPath();ctx.moveTo(...p[0]);ctx.lineTo(...p[1]);ctx.stroke();
      for(const [px,py] of p.slice(2)) {
        ctx.beginPath();ctx.arc(px,py,Math.max(2,side*.018),0,2*Math.PI);
        ctx.fillStyle='#59efce';ctx.fill();ctx.strokeStyle='#174a40';ctx.lineWidth=1;ctx.stroke();
      }
      const legend=card.querySelector('.photo-detail');
      legend.hidden=false;legend.lastElementChild.hidden=p.length<4;
    }
    const crop=card.querySelector('.shot-crop'), scale=Math.min(2,360/Math.max(X-x,Y-y));
    crop.width=Math.max(1,Math.round((X-x)*scale));crop.height=Math.max(1,Math.round((Y-y)*scale));
    crop.getContext('2d').drawImage(full,x,y,X-x,Y-y,0,0,crop.width,crop.height);
    crop.hidden=false;
  }
  return card;
}

// Compare decoded views, so a renamed or recompressed copy cannot supply a second vote.
function fingerprint(image) {
  const thumb=createCanvas(40,40),ctx=thumb.getContext('2d',{willReadFrequently:true});
  ctx.drawImage(image,0,0,40,40);
  return ctx.getImageData(0,0,40,40).data;
}
function repeats(a,b) {
  let sum=0, delta=0;
  const count=a.length*.75;
  for(let i=0;i<a.length;i++) if(i%4!==3) delta+=a[i]-b[i];
  delta/=count;
  for(let i=0;i<a.length;i++) if(i%4!==3) sum+=Math.abs(a[i]-b[i]-delta);
  return sum/count<3;
}
function pixels(image) {
  return image.getContext('2d').getImageData(0,0,image.width,image.height).data.buffer;
}

function stopPending() {
  if (pending) {clearTimeout(pending.timer);pending.reject(new Error('요청 취소'));pending=null;}
}
function infer(image, previous, id) {
  if (!worker) worker=new Worker(new URL('./photo-worker.js?v=2',import.meta.url));
  return new Promise((resolve,reject)=>{
    const fail=()=>{
      worker?.terminate();worker=null;clearTimeout(pending?.timer);pending=null;
      reject(new Error('판독기를 실행하지 못했습니다. 연결을 확인하고 같은 사진을 다시 선택해 주세요.'));
    };
    worker.onerror=fail;
    pending={reject,timer:setTimeout(fail,180000)};
    worker.onmessage=({data})=>{
      if(data.id!==id || id!==generation) return;
      if(data.type==='reading'){el('photo-status').textContent='바늘과 표시 띠를 읽는 중…';return;}
      if(data.type==='error'){fail();return;}
      clearTimeout(pending.timer);pending=null;resolve(data);
    };
    const frame={id,width:image.width,height:image.height,pixels:pixels(image)};
    const transfers=[frame.pixels];
    if(previous) {
      frame.previous={width:previous.image.width,height:previous.image.height,pixels:pixels(previous.image),result:previous.result};
      transfers.push(frame.previous.pixels);
    }
    worker.postMessage(frame,transfers);
  });
}
async function decode(file) {
  if(!file.size || file.size>30*1024*1024) throw Error('30 MB 이하의 사진을 선택해 주세요.');
  const url=URL.createObjectURL(file);
  try {
    const img=new Image();img.src=url;
    try {await img.decode();} catch {throw Error('사진을 열 수 없습니다. JPG, PNG 또는 WebP로 다시 넣어 주세요.');}
    const ratio=Math.min(1,1600/Math.max(img.naturalWidth,img.naturalHeight));
    const image=createCanvas(Math.max(1,Math.round(img.naturalWidth*ratio)),Math.max(1,Math.round(img.naturalHeight*ratio)));
    const ctx=image.getContext('2d',{willReadFrequently:true});
    ctx.fillStyle='white';ctx.fillRect(0,0,image.width,image.height);ctx.drawImage(img,0,0,image.width,image.height);
    return image;
  } finally {URL.revokeObjectURL(url);}
}
async function addPhoto(load,name,first,example='') {
  const id=++generation;
  stopPending();
  if(first) {records=[];views.replaceChildren();sampleMode=example;renderSummary();}
  const index=records.length;
  el('photo-next').disabled=true;
  el('photo-status').textContent=ordinals[index]+' 준비 중…';
  try {
    const image=await decode(await load());
    if(id!==generation) return;
    const thumb=fingerprint(image);
    if(records.some(r=>repeats(r.thumb,thumb))) throw Error('앞서 넣은 사진과 같은 시점입니다. 실제 위치를 옮겨 다시 찍은 사진을 넣어 주세요.');
    el('photo-status').textContent=ordinals[index]+' 판독 중… 첫 실행에는 모델을 내려받습니다.';
    const prior=records.find(r=>r.result.state==='unreadable');
    const {result,recovered}=await infer(image,prior,id);
    if(id!==generation) return;
    if(recovered) {
      prior.result=recovered;
      const i=records.indexOf(prior);views.children[i].replaceWith(drawCard(prior,i));
    }
    const record={image,thumb,result,name};
    records.push(record);views.append(drawCard(record,index));
    el('photo-status').textContent='';
  } catch(error) {
    if(id!==generation) return;
    el('photo-status').textContent=error.message;
  } finally {
    if(id===generation) renderSummary();
  }
}
function startSample(key,first) {
  const [path,name] = series[key]?.[first ? 0 : records.length] || samples[key];
  addPhoto(async()=>{
    const r=await fetch(new URL(path,import.meta.url));
    if(!r.ok)throw Error('예시 사진을 불러오지 못했습니다. 다시 선택해 주세요.');
    return r.blob();
  },name,first,key);
}
function pick(mode) {fileMode=mode;input.click();}
el('photo-pick').onclick=()=>pick('first');
el('photo-next').onclick=()=>sampleMode ? startSample(sampleMode,false) : pick('next');
input.onchange=()=>{
  const file=input.files[0];input.value='';
  if(file)addPhoto(()=>file,file.name,fileMode==='first');
};
for(const b of app.querySelectorAll('[data-series],[data-photo]')) b.onclick=()=>startSample(b.dataset.series || b.dataset.photo,true);
for(const event of ['dragenter','dragover']) app.addEventListener(event,e=>{e.preventDefault();app.classList.add('dragging');});
app.addEventListener('dragleave',e=>{if(!app.contains(e.relatedTarget))app.classList.remove('dragging');});
app.addEventListener('drop',e=>{
  e.preventDefault();app.classList.remove('dragging');
  if(e.dataTransfer.files.length!==1){el('photo-status').textContent='촬영 순서대로 한 장씩 넣어 주세요.';return;}
  if(pending || (records.length && el('photo-next').disabled))return;
  if(!sampleMode && records.length && el('photo-follow').hidden){el('photo-status').textContent='다른 소화기는 새 점검 시작으로 열어 주세요.';return;}
  const file=e.dataTransfer.files[0];
  addPhoto(()=>file,file.name,!records.length || Boolean(sampleMode));
});
