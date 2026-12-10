const film = document.getElementById('patrol-film');
const chapters = [...document.querySelectorAll('button[data-at]')];
function highlightChapter() {
  const active = chapters.filter(button => Number(button.dataset.at) <= film.currentTime + 0.04).pop();
  for (const button of chapters) button.setAttribute('aria-pressed', String(button === active));
}
for (const button of chapters) {
  button.addEventListener('click', () => {
    film.currentTime = Number(button.dataset.at);
    highlightChapter();
    film.play().catch(() => {});
  });
}
film.addEventListener('timeupdate', highlightChapter);
const switches = document.querySelectorAll('button[data-serial]');
const images = document.querySelectorAll('img[data-kind]');
for (const button of switches) {
  button.addEventListener('click', () => {
    const serial = button.dataset.serial;
    for (const other of switches) other.setAttribute('aria-pressed', String(other === button));
    for (const img of images) {
      img.src = 'inspection/study/' + serial + '-' + img.dataset.kind + '.jpg';
      img.alt = img.alt.replace(/^\d{6}/,serial);
    }
    document.getElementById('quality-caption').textContent = '제조번호 ' + serial + ' · 위는 압력계, 아래는 내용연한 라벨입니다.';
  });
}
