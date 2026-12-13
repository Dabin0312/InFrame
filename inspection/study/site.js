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
// Use the original crop for each preview so enlarging it does not magnify JPEG blocks.
for (const preview of document.querySelectorAll('.quality-preview')) {
  const source = preview.querySelector('img');
  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  const context = canvas.getContext('2d');
  if (!context) continue;

  function drawPreview() {
    if (!source.naturalWidth) return;
    canvas.width = Number(preview.dataset.sampleWidth);
    canvas.height = Math.max(1, Math.round(canvas.width * source.naturalHeight / source.naturalWidth));
    context.imageSmoothingEnabled = true;
    context.imageSmoothingQuality = 'high';
    context.drawImage(source, 0, 0, canvas.width, canvas.height);
    preview.append(canvas);
  }

  source.addEventListener('load', drawPreview);
  if (source.complete) drawPreview();
}

for (const button of switches) {
  button.addEventListener('click', () => {
    if (button.getAttribute('aria-pressed') === 'true') return;
    const serial = button.dataset.serial;
    for (const other of switches) other.setAttribute('aria-pressed', String(other === button));
    for (const img of images) {
      img.parentElement.querySelector('canvas')?.remove();
      img.src = 'inspection/study/' + serial + '-' + img.dataset.kind + '.jpg';
      img.alt = img.alt.replace(/^\d{6}/,serial);
    }
    const caption = document.querySelector('.quality-grid figure:first-child figcaption');
    if (caption) caption.textContent = serial + ' · 압력계와 라벨';
    document.getElementById('quality-caption').textContent = '제조번호 ' + serial + ' · 위는 압력계, 아래는 내용연한 라벨입니다.';
  });
}
