const menu = document.querySelector('.menu');
if (menu) menu.addEventListener('click', () => { const nav = document.querySelector('nav'); const opened = nav.classList.toggle('open'); menu.setAttribute('aria-expanded', String(opened)); });
document.querySelectorAll('.reveal').forEach(button => button.addEventListener('click', () => { const input = button.parentElement.querySelector('input'); const visible = input.type === 'password'; input.type = visible ? 'text' : 'password'; button.textContent = visible ? 'Hide' : 'Show'; }));
const drop = document.querySelector('#drop');
if (drop) { const input = drop.querySelector('input'); for (const event of ['dragenter', 'dragover']) drop.addEventListener(event, e => { e.preventDefault(); drop.classList.add('drag'); }); for (const event of ['dragleave', 'drop']) drop.addEventListener(event, e => { e.preventDefault(); drop.classList.remove('drag'); }); drop.addEventListener('drop', e => { if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; input.dispatchEvent(new Event('change')); } }); input.addEventListener('change', () => { if(input.files.length) drop.querySelector('strong').textContent = input.files[0].name; }); }
const scanForm = document.querySelector('.scan-form');
if (scanForm) {
  const fileInput = scanForm.querySelector('[name=file]');
  const maxMB = Number(fileInput.dataset.maxMb);
  fileInput.addEventListener('change', () => {
    const tooLarge = fileInput.files[0]?.size > maxMB * 1024 * 1024;
    fileInput.setCustomValidity(tooLarge ? 'Choose a PDF of ' + maxMB + ' MB or less.' : '');
    if (tooLarge) fileInput.reportValidity();
  });
  scanForm.addEventListener('submit', () => {
    scanForm.querySelector('.scan-status').hidden = false;
    scanForm.querySelector('button[type=submit]').disabled = true;
  });
}

// The reveal is immediately skippable; it never blocks navigation or authentication.
const intro = document.querySelector('.intro');
if (intro) {
  const advance = () => document.querySelector('.hero')?.scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
  intro.querySelector('.intro-skip')?.addEventListener('click', advance);

}
if (matchMedia('(hover: hover) and (prefers-reduced-motion: no-preference)').matches) {
  let pending = false;
  document.addEventListener('pointermove', event => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => { document.body.style.setProperty('--x', `${event.clientX}px`); document.body.style.setProperty('--y', `${event.clientY}px`); pending = false; });
  }, {passive: true});
}
