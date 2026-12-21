(() => {
  const lab = document.querySelector('#lab');
  const panel = lab.querySelector('#selection');
  const status = lab.querySelector('#lab-status');
  const output = lab.querySelector('#lab-results');
  const choices = [...lab.querySelectorAll('[name=samples]')];
  const picker = lab.querySelector('[name=files]');
  const drop = lab.querySelector('.file-drop');
  const limit = Number(lab.dataset.limit);
  const batchMB = Number(lab.dataset.batchMb);
  const job = lab.querySelector('textarea');
  const descriptions = {sample: job.defaultValue, custom: ''};
  let source = 'sample';
  let busy = false;

  function sync() {
    const count = source === 'sample' ? choices.filter(c => c.checked).length : picker.files.length;
    const oversized = source === 'custom' && [...picker.files].some(f => f.size > 4 * 1024 * 1024);
    const overBatch = source === 'custom' && batchMB && [...picker.files].reduce((n, f) => n + f.size, 0) > batchMB * 1024 * 1024;
    const invalid = source === 'custom' && [...picker.files].some(f => !/\.pdf$/i.test(f.name));
    const error = oversized ? 'Each PDF must be 4 MB or less.' : invalid ? 'Choose PDF files only.' :
      overBatch ? 'Select no more than ' + batchMB + ' MB in total.' :
      count > limit ? 'Select up to ' + limit + ' documents.' : '';
    lab.querySelector('#selected-count').textContent = error || count + ' CV' + (count === 1 ? '' : 's') + ' selected';
    lab.querySelectorAll('.run').forEach(btn => {
      btn.disabled = busy || !count || Boolean(error);
      btn.querySelector('span').textContent = busy ? 'Scanning…' :
        source === 'sample' ? 'Run demo scan' : 'Scan my PDFs';
    });
    lab.querySelector('.upload-link').disabled = busy;
    lab.querySelector('.chosen').replaceChildren(...[...picker.files].map(file => {
      const item = document.createElement('li');
      item.textContent = file.name + ' · ' + Math.ceil(file.size / 1024) + ' KB';
      return item;
    }));
  }

  function switchTo(next) {
    descriptions[source] = job.value;
    source = next;
    job.value = descriptions[next];
    panel.querySelectorAll('[data-source]').forEach(btn => {
      btn.setAttribute('aria-pressed', String(btn.dataset.source === next));
    });
    lab.querySelector('#samples').hidden = next !== 'sample';
    lab.querySelector('#custom').hidden = next !== 'custom';
    choices.forEach(c => { c.disabled = next !== 'sample'; });
    picker.disabled = next !== 'custom';
    output.replaceChildren();
    status.textContent = '';
    sync();
  }

  panel.querySelectorAll('[data-source]').forEach(btn => {
    btn.addEventListener('click', () => { if (btn.dataset.source !== source) switchTo(btn.dataset.source); });
  });
  lab.querySelector('.upload-link').addEventListener('click', () => {
    switchTo('custom');
    panel.scrollIntoView({block: 'nearest'});
    picker.click();
  });
  panel.addEventListener('change', sync);
  lab.addEventListener('reset', () => requestAnimationFrame(() => {
    source = 'sample';
    descriptions.custom = '';
    panel.querySelector('details').open = false;
    switchTo('sample');
  }));
  drop.addEventListener('dragover', event => {
    event.preventDefault();
    if (!busy) drop.classList.add('over');
  });
  drop.addEventListener('dragleave', () => drop.classList.remove('over'));
  drop.addEventListener('drop', event => {
    event.preventDefault();
    drop.classList.remove('over');
    if (busy) return;
    picker.files = event.dataTransfer.files;
    sync();
  });

  lab.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy) return;
    const body = new FormData(lab);
    busy = panel.disabled = true;
    lab.classList.add('scanning');
    output.replaceChildren();
    status.textContent = 'Analyzing your selected PDFs…';
    status.focus();
    sync();
    try {
      const response = await fetch(lab.action, {
        method: 'POST', body, headers: {'X-Demo-View': 'results'}
      });
      if (!response.ok) {
        const problem = await response.json().catch(() => ({}));
        throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Could not complete the scan. Please retry.');
      }
      // Only the same-origin Jinja report fragment is inserted; PDF text is autoescaped.
      const html = await response.text();
      if (response.redirected || !html.trim()) throw new Error('No report returned. Please reload.');
      output.innerHTML = html;
      const reports = output.querySelectorAll('.review');
      status.textContent = reports.length ? 'Scan complete' : 'No PDFs could be analyzed.';
      output.focus({preventScroll: true});
      output.scrollIntoView({block: 'start'});
    } catch (error) {
      status.textContent = error.message;
    } finally {
      busy = panel.disabled = false;
      lab.classList.remove('scanning');
      sync();
    }
  });

  output.addEventListener('click', event => {
    const active = event.target.closest('[data-level]');
    if (!active) return;
    output.querySelectorAll('[data-level]').forEach(btn => btn.setAttribute('aria-pressed', String(btn === active)));
    const level = active.dataset.level;
    output.querySelectorAll('.review').forEach(row => { row.hidden = level !== 'ALL' && row.dataset.risk !== level; });
    output.querySelector('#empty-risk').hidden = !!output.querySelector('.review:not([hidden])');
  });
  sync();
})();
