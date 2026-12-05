const element = id => document.getElementById(id);
const app = element('photo-app');
const fileInput = element('photo-file');
const preview = element('photo-canvas');
const crop = element('photo-crop');
const original = document.createElement('canvas');
const maxSide = 1600;
let generation = 0;
let worker;
let timer;
const samples = {
  campus: ['../dial-k356.jpg','한국해양대 · K356'],
  normal: ['sample-inside.jpg','정상 참조 기기'],
  covered: ['../castle-covered-last.jpg','Castle · 가린 계기']
};

function report(title, note, state='') {
  element('photo-result').textContent = title;
  element('photo-result').dataset.state = state;
  element('photo-hint').textContent = note;
}
function reset(name) {
  clearTimeout(timer);
  element('photo-name').textContent = name + ' · 단일 사진';
  element('photo-empty').hidden = false;
  preview.hidden = true;
  crop.hidden = true;
  element('photo-legend').hidden = true;
  report('사진 여는 중','원본 방향과 크기를 확인합니다.');
  return ++generation;
}
function draw(result={}) {
  preview.width=original.width;
  preview.height=original.height;
  const ctx=preview.getContext('2d');
  ctx.drawImage(original,0,0);
  const boxes=result.box ? [result.box] : result.boxes || [];
  for (const [x,y,X,Y] of boxes) {
    ctx.strokeStyle='#0a6459'; ctx.lineWidth=Math.max(1.5,Math.min(X-x,Y-y)*.011);
    ctx.strokeRect(x,y,X-x,Y-y);
  }
  if (!result.box) return;
  const [x,y,X,Y]=result.box;
  const side=Math.min(X-x,Y-y);
  if (side<1) return;
  const points=result.points || [];
  if (points.length>=2) {
    ctx.strokeStyle='#ffb32f'; ctx.lineWidth=Math.max(1.6,side*.014);
    ctx.beginPath();ctx.moveTo(...points[0]);ctx.lineTo(...points[1]);ctx.stroke();
    for (const [px,py] of points.slice(2)){
      ctx.beginPath();ctx.arc(px,py,Math.max(2,side*.018),0,2*Math.PI);
      ctx.fillStyle='#59efce';ctx.fill();ctx.strokeStyle='#174a40';ctx.lineWidth=1;ctx.stroke();
    }
    element('photo-legend').hidden=false;
    element('band-key').hidden=points.length<4;
  }
  const scale=Math.min(2,360/Math.max(X-x,Y-y));
  crop.width=Math.max(1,Math.round((X-x)*scale));
  crop.height=Math.max(1,Math.round((Y-y)*scale));
  crop.getContext('2d').drawImage(preview,x,y,X-x,Y-y,0,0,crop.width,crop.height);
  crop.hidden=false;
}
const holds={
  no_dial:'계기판을 찾지 못했습니다. 소화기 상단의 둥근 계기를 화면 중앙에 크게 담아 주세요.',
  multiple:'계기 후보가 여러 개입니다. 확인할 소화기 한 대의 계기만 보이도록 가까이 찍어 주세요.',
  small:'계기가 너무 작습니다. 가까이 가서 바늘과 표시 띠가 선명하게 보이도록 찍어 주세요.',
  oblique:'계기가 비스듬하게 보입니다. 계기 정면에서 다시 찍어 주세요.',
  conflict:'바늘과 표시 띠를 읽은 결과가 서로 달랐습니다. 반사를 피해 조금 옆에서 다시 찍어 주세요.',
  unclear:'바늘과 표시 띠를 함께 확인하기 어렵습니다. 초점을 계기에 맞추고 반사가 덜한 위치에서 다시 찍어 주세요.'
};
function showResult(result) {
  draw(result);
  if (result.state==='inside') report('표시 범위 안','이 사진에서 바늘이 사용압력 띠 안에 보입니다.',result.state);
  else if (result.state==='outside') report('표시 범위 밖','이 사진에서 바늘이 사용압력 띠를 벗어났습니다. 다른 시점의 사진과 함께 담당자가 확인할 대상입니다.',result.state);
  else report('판독 보류',holds[result.reason] || holds.unclear,'unreadable');
}
function workerError() {
  clearTimeout(timer);
  worker?.terminate(); worker=null;
  report('판독기를 실행하지 못했습니다','연결을 확인하고 사진을 다시 선택해 주세요. 최신 Chrome, Edge 또는 Safari에서 이용할 수 있습니다.');
}
function getWorker() {
  if (worker) return worker;
  worker=new Worker(new URL('./photo-worker.js',import.meta.url));
  worker.onerror=workerError;
  worker.onmessage=({data})=>{
    if (data.id!==generation) return;
    if(data.type==='reading') return report('계기 읽는 중','바늘 방향과 제조사가 표시한 사용압력 띠를 대조합니다.');
    clearTimeout(timer);
    if(data.type==='error') workerError();
    else showResult(data.result);
  };
  return worker;
}
async function openPhoto(fileOrRequest, name) {
  const id=reset(name);
  let objectURL;
  try {
    const file=await fileOrRequest();
    if(id!==generation) return;
    if (!file.size || file.size>30*1024*1024) throw Error('30 MB 이하 사진 한 장을 선택해 주세요.');
    objectURL=URL.createObjectURL(file);
    const img=new Image();
    img.src=objectURL;
    try { await img.decode(); } catch { throw Error('사진을 열 수 없습니다. JPG, PNG 또는 WebP로 저장해서 다시 넣어 주세요.'); }
    if(id!==generation) return;
    const ratio=Math.min(1,maxSide/Math.max(img.naturalWidth,img.naturalHeight));
    original.width=Math.max(1,Math.round(img.naturalWidth*ratio));
    original.height=Math.max(1,Math.round(img.naturalHeight*ratio));
    const ctx=original.getContext('2d',{willReadFrequently:true});
    ctx.fillStyle='white';ctx.fillRect(0,0,original.width,original.height);
    ctx.drawImage(img,0,0,original.width,original.height);
    element('photo-empty').hidden=true;preview.hidden=false;draw();
    report('판독기 준비 중','첫 실행에는 내려받을 모델이 있어 시간이 조금 걸립니다.');
    const pixels=ctx.getImageData(0,0,original.width,original.height).data;
    timer=setTimeout(()=>{if(id===generation) workerError();},180000);
    getWorker().postMessage({id,width:original.width,height:original.height,pixels:pixels.buffer},[pixels.buffer]);
  } catch(error) {
    if(id===generation) {clearTimeout(timer);report('사진 처리 중단',error.message);}
  } finally {
    if(objectURL) URL.revokeObjectURL(objectURL);
  }
}
function chooseFile(file) {
  if(file) openPhoto(()=>file,file.name);
}
element('photo-pick').onclick=()=>fileInput.click();
fileInput.onchange=()=>{ chooseFile(fileInput.files[0]);fileInput.value=''; };
for(const button of app.querySelectorAll('[data-photo]')) button.onclick=()=>{
  const [path,name]=samples[button.dataset.photo];
  openPhoto(async()=>{
    const r=await fetch(new URL(path,import.meta.url));
    if(!r.ok) throw Error('예시 사진을 불러오지 못했습니다. 다시 선택해 주세요.');
    return r.blob();
  },name);
};
for(const event of ['dragenter','dragover']) app.addEventListener(event,e=>{
  e.preventDefault();app.classList.add('dragging');
});
app.addEventListener('dragleave',e=>{if(!app.contains(e.relatedTarget)) app.classList.remove('dragging');});
app.addEventListener('drop',e=>{
  e.preventDefault();app.classList.remove('dragging');chooseFile(e.dataTransfer.files[0]);
});
