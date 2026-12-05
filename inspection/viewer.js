'use strict';
const sceneSelector = document.querySelector('#case');
const player = document.querySelector('#clip');
const descriptions = {
  'castle-installed': ['Castle · E02', '두 번째 관측에서 바늘이 표시 띠 밖에 있음을 확인해 35스텝에 촬영을 마쳤습니다.'],
  'castle-covered': ['Castle · E01', '계기판이 가려져 촬영 예산이 끝날 때까지 압력 판정을 보류했습니다.'],
  'apartment-installed': ['Apartment · E02', '첫 사진에서 보류한 계기를 다시 촬영해 53스텝에 압력 이상을 확인했습니다.'],
  'apartment-covered': ['Apartment · E01', '가린 계기를 여러 위치에서 촬영했습니다. 마지막 사진까지 압력 상태를 확정하지 않았습니다.']
};
sceneSelector.addEventListener('change', () => {
  const key = sceneSelector.value;
  const base = 'inspection/' + key;
  player.pause();
  player.poster = base + '-last.jpg';
  player.src = base + '-video.mp4';
  player.load();
  for (const role of ['first','last']) {
    const target = document.querySelector('#' + role + '-photo');
    target.href = base + '-' + role + '.jpg';
    target.querySelector('img').src = target.href;
    target.querySelector('img').alt = descriptions[key][0] + (role === 'first' ? ' 첫 사진' : ' 마지막 사진');
  }
  document.querySelector('#route').href = base + '-route.png';
  document.querySelector('#case-title').textContent = descriptions[key][0];
  document.querySelector('#case-detail').textContent = descriptions[key][1];
});
