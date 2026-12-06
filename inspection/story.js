'use strict';
const captures = [
  ['cabin-first-9.20.jpg', '9.20초에 본 선실 소화기의 첫 사진', '첫 관측은 판독 보류 · 바늘과 표시 띠가 함께 보이는 위치로 이동'],
  ['cabin-standard-10.50.jpg', '10.50초에 더 가까이에서 찍은 선실 소화기 압력계', '한 시점에서 표시 범위 밖 · 다른 시점에서 재확인'],
  ['cabin-near-11.90.jpg', '11.90초에 옆에서 본 선실 소화기의 바늘과 표시 띠', '두 시점 모두 표시 범위 밖 · 담당자 점검 요청 대상']
];
const shotButtons = document.querySelectorAll('.seq-tabs button');
for (const button of shotButtons) {
  button.addEventListener('click', () => {
    const [file, alt, caption] = captures[Number(button.dataset.shot)];
    const image = document.getElementById('seq-image');
    image.src = 'inspection/browser/' + file;
    image.alt = alt;
    document.getElementById('seq-caption').textContent = caption;
    for (const other of shotButtons) other.setAttribute('aria-pressed', String(other === button));
  });
}
