'use strict';

(async function inspectionReplay() {
  const get = id => document.getElementById(id);
  const video = get('clip');
  const seek = get('seek');
  const rooms = document.querySelectorAll('[data-room]');
  const fallback = '영상 아래 기본 재생 도구를 사용할 수 있습니다.';
  let traces;
  try {
    const response = await fetch('inspection/patrol-traces.json');
    if (!response.ok) throw new Error(response.statusText);
    traces = await response.json();
  } catch {
    get('case-detail').textContent = '경로 기록을 불러올 수 없습니다. ' + fallback;
    document.querySelectorAll('.scene-options button,.scene-options select,.transport-controls button,.transport-controls input').forEach(el => { el.disabled = true; });
    get('route-map').style.visibility = 'hidden';
    return;
  }
  video.controls = false;
  let room = 'castle';
  let scene;
  let projected;
  let lastStep;

  function setPosition(id, x, y, angle = 0) {
    get(id).setAttribute('transform', 'translate(' + x + ' ' + y + ') rotate(' + angle + ')');
  }
  function setupMap() {
    const xs = scene.route.map(p => p[0]).concat(scene.goal[0]);
    const zs = scene.route.map(p => p[1]).concat(scene.goal[1]);
    const minX = Math.min(...xs), maxX = Math.max(...xs);
    const minZ = Math.min(...zs), maxZ = Math.max(...zs);
    const pixels = Math.min(222 / Math.max(maxX-minX, .8), 132 / Math.max(maxZ-minZ, .8));
    const ox = 170 - pixels * (maxX+minX)/2;
    const oz = 102 - pixels * (maxZ+minZ)/2;
    const project = (x,z) => [ox+x*pixels,oz+z*pixels].map(n => +n.toFixed(2));
    projected = scene.route.map(p => project(p[0],p[1]));
    let grid = '';
    const spacing = pixels*.5;
    for (let x = ((ox%spacing)+spacing)%spacing; x < 340; x+=spacing) grid += 'M'+x+' 0v210 ';
    for (let y = ((oz%spacing)+spacing)%spacing; y < 210; y+=spacing) grid += 'M0 '+y+'h340 ';
    const gridLine = document.createElementNS('http://www.w3.org/2000/svg','path');
    gridLine.setAttribute('d',grid);
    get('grid').replaceChildren(gridLine);
    get('whole').setAttribute('d','M'+projected.join(' L'));
    get('start').setAttribute('cx',projected[0][0]);
    get('start').setAttribute('cy',projected[0][1]);
    setPosition('device',...project(...scene.goal));
    get('device').querySelector('text').textContent = scene.asset;
    get('scale').querySelector('path').setAttribute('d','M0 -3v3h'+spacing+'v-3');
    setPosition('scale',12,198);
  }
  function draw(step) {
    step = Math.min(scene.route.length-1,Math.max(0,step));
    if (lastStep===step) return;
    lastStep = step;
    seek.value = step;
    get('clock').textContent = (step/scene.fps).toFixed(2)+' s';
    get('travel').setAttribute('d','M'+projected.slice(0,step+1).join(' L'));
    setPosition('pose',...projected[step],-scene.route[step][2]*180/Math.PI);
  }
  function seekStep(step) {
    if (video.readyState < 1) return;
    video.currentTime = step/scene.fps;
    draw(step);
  }
  function showCase() {
    const condition = get('condition').value;
    const key = room+'-'+condition;
    scene = traces[key];
    const base = 'inspection/'+key;
    const label = (room==='castle'?'Castle':'Apartment')+' · '+scene.asset;
    video.pause();
    video.poster = base+'-start.jpg';
    video.src = base+'-video.mp4';
    video.load();
    for (const name of ['first','last']) {
      const link = get(name+'-photo');
      link.href = base+'-'+name+'.jpg';
      link.firstElementChild.src = link.href;
      link.firstElementChild.alt = label+(name==='first'?' 첫 판독 사진':' 마지막 판독 사진');
    }
    get('route-link').href=base+'-route.png';
    get('case-title').textContent=label;
    get('case-detail').textContent=scene.stop===null
      ? '계기 가림 · 마지막 시점까지 압력 판독 보류'
      : '첫 판독 보류 → '+scene.stop+'스텝에 두 시점 합의 · 압력 범위 밖';
    get('jump-a').hidden=scene.stop===null || !scene.attempts.length;
    get('jump-end').textContent=scene.stop===null?'마지막 장면 ↗':'시점 B · 판정';
    rooms.forEach(button => button.setAttribute('aria-pressed',String(button.dataset.room===room)));
    seek.max=scene.route.length-1;
    setupMap();
    lastStep=-1;
    draw(0);
    updatePlay();
  }
  function updatePlay() {
    get('play').textContent=video.paused?'▶':'Ⅱ';
    get('play').setAttribute('aria-label',video.paused?'영상 재생':'일시 정지');
  }
  rooms.forEach(button => button.addEventListener('click',() => {
    if (button.dataset.room!==room) { room=button.dataset.room; showCase(); }
  }));
  get('condition').addEventListener('change',showCase);
  seek.addEventListener('input',() => seekStep(Number(seek.value)));
  get('jump-first').addEventListener('click',() => { video.pause(); seekStep(scene.first); });
  get('jump-a').addEventListener('click',() => { video.pause(); seekStep(scene.attempts[0]); });
  get('jump-end').addEventListener('click',() => { video.pause(); seekStep(scene.stop??scene.route.length-1); });
  get('play').addEventListener('click',async () => {
    if (!video.paused) { video.pause(); return; }
    if (lastStep>=scene.route.length-1) seekStep(0);
    try { await video.play(); } catch { video.controls=true; }
  });
  for (const event of ['play','pause','ended']) video.addEventListener(event,updatePlay);
  for (const event of ['timeupdate','seeked','loadeddata']) video.addEventListener(event,() => draw(Math.floor(video.currentTime*scene.fps+1e-5)));
  if ('requestVideoFrameCallback' in video) {
    function frame(time, metadata) {
      draw(Math.round(metadata.mediaTime*scene.fps));
      video.requestVideoFrameCallback(frame);
    }
    video.requestVideoFrameCallback(frame);
  }
  showCase();
})().catch(error => console.error('Inspection replay:',error));
