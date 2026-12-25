const $ = id => document.getElementById(id);
const extension = location.protocol === 'chrome-extension:';
const service = path => trapServer + path;
let session, selection, pending, connection;
for (const [id, path] of Object.entries({home:'/dashboard', history:'/history', signIn:'/login', help:'/extension'}))
  $(id).href = service(path);

function show(id, visible) { $(id).hidden = !visible; }
function text(id, value) { $(id).textContent = value; }
function node(tag, value) {
  const element = document.createElement(tag);
  element.textContent = value;
  return element;
}
function warn(message, isConnection = false) {
  $('notice').classList.toggle('connection',isConnection);
  text('notice', message);
  show('notice', Boolean(message));
}
function render() {
  show('selected', !!selection);
  show('recent', extension && !selection);
  for (const id of ['empty','drop','sample']) show(id, !selection);
  show('login', !session);
  $('scan').disabled = !session || !selection;
  show('scan', !!session);
  $('ai').disabled = !session?.ai;
  text('status', pending ? 'Scanning' : session ? 'Connected' : 'Not connected');
  text('account', session ? session.name : new URL(trapServer).host);
  text('limit', session ? session.maxMB + ' MB max' : '');
  text('aiHint', session?.ai ? 'Also share extracted text and job with Google' : 'Not configured on this server');
  text('saveHint', $('save').checked ? 'Save findings and CV text to your history' : 'Temporary review · not saved');
  text('privacy', 'Scan sends the selected PDF to ' + new URL(trapServer).host + '. ' +
    ($('ai').checked ? 'Gemini enabled.' : 'Python rules only.') + ' No OCR.');
}
function clearResult() {
  for (const id of ['notes','findings','bars','transcript','reason','resultName','level','delta','engine'])
    $(id).replaceChildren();
  for (const id of ['download','print','original','cleaned']) $(id).onclick = null;
  for (const id of ['report','previous']) $(id).removeAttribute('href');
}
function reset() {
  pending?.abort();
  pending = selection = null;
  $('file').value = '';
  text('filename','');
  text('origin','');
  $('result').querySelectorAll('details').forEach(row => row.open = false);
  show('entry',true);
  show('busy',false);
  show('result',false);
  clearResult();
  warn('');
  render();
}
function select(name, source, load) {
  reset();
  selection = {load};
  text('filename', name);
  text('origin', source);
  render();
}
async function connect() {
  const run = connection = Symbol();
  try {
    const response = await fetch(service('/api/extension/session'), {
      credentials:'include', cache:'no-store', redirect:'error', signal:AbortSignal.timeout(10000)
    });
    if (response.status === 401) throw Error('Sign in in the same browser, then return here. Your PDF has not been sent.');
    if (!response.ok) throw Error('The review service is unavailable. Try again shortly.');
    const account = await response.json();
    if (connection !== run) return;
    if (session && session.csrf !== account.csrf) {
      reset();
      $('job').value = '';
      $('save').checked = $('ai').checked = false;
    }
    session = account;
    if (!session.ai) $('ai').checked = false;
    if ($('notice').classList.contains('connection')) warn('');
  } catch (error) {
    if (connection !== run) return;
    if (session) {
      reset();
      $('job').value = '';
      $('save').checked = $('ai').checked = false;
    }
    session = null;
    warn(error instanceof TypeError ? 'Cannot reach ' + trapServer + '. Check your connection and site access.' : error.message, true);
  }
  render();
}
function localFile(file) {
  if (file) select(file.name, Math.ceil(file.size / 1024) + ' KB · Local file', () => file);
}
$('file').onchange = event => localFile(event.target.files[0]);
document.ondragover = event => { event.preventDefault(); $('drop').classList.add('drag'); };
document.ondragleave = () => $('drop').classList.remove('drag');
document.ondrop = event => {
  event.preventDefault();
  $('drop').classList.remove('drag');
  if (!pending) localFile(event.dataTransfer.files[0]);
};
$('clear').onclick = $('again').onclick = $('cancel').onclick = reset;
$('ai').onchange = $('save').onchange = render;
$('refresh').onclick = connect;
$('sample').onclick = () => select('02_white_text_attack.pdf', 'Sample · Hidden instruction', async () => {
  const response = await fetch(service('/demo/02_white_text_attack.pdf'), {redirect:'error'});
  if (!response.ok) throw Error('Sample unavailable.');
  return new File([await response.blob()], '02_white_text_attack.pdf');
});

$('scan').onclick = async () => {
  if (!session || !selection || pending) return;
  const run = pending = new AbortController();
  const max = session.maxMB * 1024 * 1024;
  warn('');
  show('entry',false);
  show('busy',true);
  text('progress','Reading the selected PDF…');
  render();
  try {
    const file = await selection.load(max);
    if (file.size > max) throw Error('Choose a PDF under ' + session.maxMB + ' MB.');
    if (!(await file.slice(0,1024).text()).includes('%PDF-'))
      throw Error('No PDF found. Open the actual document, or drop a downloaded PDF here.');
    if (pending !== run) return;
    const form = new FormData();
    form.set('token',session.csrf);
    form.set('file',file);
    form.set('job',$('job').value.trim());
    form.set('save',$('save').checked);
    form.set('ai',$('ai').checked);
    text('progress', $('ai').checked ? 'Checking PDF structure, Python rules and Gemini feedback…' : 'Checking PDF structure, hidden text and instructions…');
    const response = await fetch(service('/api/extension/scan'), {
      method:'POST', body:form, credentials:'include', redirect:'error', signal:run.signal
    });
    if (pending !== run) return;
    if ([401,403].includes(response.status)) {
      await connect();
      throw Error('Session changed. Check your account and try again.');
    }
    if (response.status === 413) throw Error('The PDF is too large for this server.');
    const data = await response.json();
    if (pending !== run) return;
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'The PDF could not be analyzed.');
    display(data);
  } catch (error) {
    if (pending !== run) return;
    show('entry',true);
    warn(error instanceof TypeError ? 'Connection failed. Check the document and server access.' : error.message);
  } finally {
    if (pending === run) {
      pending = null;
      show('busy',false);
      render();
    }
  }
};

// Mark only exact matches in the original. PDF text is never inserted as HTML.
function highlightRemoved(original, removed) {
  const ranges = [];
  for (const item of removed) {
    if (item.kind === 'unicode_removed' || !item.text.trim()) continue;
    const index = original.indexOf(item.text);
    if (index >= 0) ranges.push([index, index + item.text.length]);
  }
  const target = $('transcript');
  target.replaceChildren();
  let cursor = 0;
  for (const [start, end] of ranges.sort((a,b) => a[0] - b[0])) {
    if (end <= cursor) continue;
    target.append(original.slice(cursor, start), node('mark',original.slice(Math.max(start,cursor), end)));
    cursor = end;
  }
  target.append(original.slice(cursor));
}

function display(data) {
  const level = data.incomplete ? 'INCOMPLETE' : data.risk.level;
  $('riskBox').dataset.risk = level;
  text('resultName', data.filename + ' · ' + data.pages + (data.pages === 1 ? ' page' : ' pages'));
  text('level', data.incomplete ? 'Incomplete review' : level[0] + level.slice(1).toLowerCase() + ' risk');
  text('reason', data.risk.reasons.join(' '));
  for (const warning of data.warnings) {
    if (warning.startsWith('No job description:')) continue;
    const item = node('div',warning);
    item.className = 'note';
    $('notes').append(item);
  }
  for (const id of ['previous','report']) {
    show(id,!!data[id]);
    if (data[id]) $(id).href = service('/reports/' + data[id]);
  }
  const score = data.scoring;
  show('scores',!!score);
  if (score) {
    text('engine', score.engine === 'rule-based' ? 'Keyword matches' : score.engine);
    for (const version of ['original','cleaned']) {
      const row = node('div', version === 'original' ? 'Original' : 'Cleaned');
      row.className = 'row';
      row.append(node('b',score[version].mean + ' / 100'));
      const meter = document.createElement('meter');
      meter.max = 100;
      meter.value = score[version].mean;
      meter.setAttribute('aria-label',version);
      $('bars').append(row,meter);
    }
    text('delta','Difference: ' + (score.delta > 0 ? '+' : '') + score.delta + ' points. ' + score.note);
  }
  text('count',data.findings.length + ' found');
  for (const [index, finding] of data.findings.entries()) {
    const details = document.createElement('details');
    const title = node('summary',finding.detection_type.replaceAll('_',' ').replace(/^./, c => c.toUpperCase()));
    title.append(node('small',finding.page ? 'Page ' + finding.page : 'Document'));
    details.append(title,node('small',finding.severity.toUpperCase() + ' · ' + Math.round(finding.confidence * 100) + '% confidence'),
                   node('p',finding.reason));
    const quote = node('blockquote', finding.text);
    quote.dir = 'auto';
    details.append(quote);
    details.open = index === 0;
    $('findings').append(details);
  }
  if (!data.findings.length) $('findings').append(node('p','No suspicious content found in the inspected text.'));
  for (const version of ['original','cleaned']) {
    $(version).onclick = () => {
      if (version === 'original') highlightRemoved(data.sanitization.original_text, data.sanitization.removed);
      else text('transcript',data.sanitization.cleaned_text);
      $('original').setAttribute('aria-pressed', version === 'original');
      $('cleaned').setAttribute('aria-pressed', version === 'cleaned');
    };
  }
  $('cleaned').click();
  for (const id of ['download','print']) $(id).disabled = !data.sanitization.cleaned_text.trim();
  $('print').onclick = () => {
    text('printCopy', data.sanitization.cleaned_text);
    window.print();
    text('printCopy', '');
  };
  $('download').onclick = () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([data.sanitization.cleaned_text], {type:'text/plain;charset=utf-8'}));
    a.download = data.filename.replace(/\.pdf$/i,'') + '-reviewed.txt';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  selection = null;
  $('file').value = '';
  show('result',true);
  window.scrollTo(0,0);
}

if (extension) text('guide','Click Scan CV beside a PDF, right-click its link, or open the PDF and click the extension icon.');
window.addEventListener('focus', () => { if (!pending) connect(); });
watchSources(select,reset,warn);
connect();
