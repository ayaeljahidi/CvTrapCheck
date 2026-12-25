// Browser-only source adapter. The server receives a File, never a URL or session cookie from the source.
const fallback = 'This app did not share a readable PDF. Download it normally, then choose Latest PDF download or drop the file here.';
const siteControl = document.querySelector('#site');
const remember = document.querySelector('#remember');
const siteLabel = document.querySelector('#siteName');
const valid = url => ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password;

async function siteOptions(source) {
  siteControl.hidden = true;
  const site = new URL(source.site);
  if (!valid(site)) return;
  const match = site.origin.replace(/:\d+$/, '') + '/*';
  const id = 'site-' + site.protocol.slice(0,-1) + '-' + site.hostname;
  const registrations = await chrome.scripting.getRegisteredContentScripts({ids:[id]});
  siteLabel.textContent = site.hostname;
  remember.checked = registrations.length > 0;
  siteControl.hidden = false;
  remember.onchange = async () => {
    try {
      if (remember.checked) {
        if (!await chrome.permissions.request({origins:[match]})) {
          remember.checked = false;
          return;
        }
        await chrome.scripting.registerContentScripts([{id, matches:[match], js:['detect.js']}]);
        await chrome.scripting.executeScript({target:{tabId:source.tab}, files:['detect.js']});
      } else {
        await chrome.scripting.unregisterContentScripts({ids:[id]});
        if (site.hostname !== new URL(trapServer).hostname)
          await chrome.permissions.remove({origins:[match]});
        siteLabel.textContent += ' · reload to clear buttons';
      }
    } catch {
      remember.checked = (await chrome.scripting.getRegisteredContentScripts({ids:[id]})).length > 0;
      siteLabel.textContent += ' · check site permissions';
    }
  };
}

// Executed inside the originating tab for blob: URLs, which are partitioned by site.
async function readBlob(href, max) {
  if (new URL(href).origin !== location.origin) return null;
  const blob = await (await fetch(href)).blob();
  if (blob.size > max) return null;
  return new Promise(resolve => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(blob);
  });
}

async function fetchFile(source, url, name, max) {
  let response;
  if (url.protocol === 'file:') {
    if (!await chrome.extension.isAllowedFileSchemeAccess())
      throw Error('In Chrome extension details, enable “Allow access to file URLs” or drop the PDF here instead.');
    response = await fetch(url);
  } else if (url.protocol === 'blob:') {
    const [frame] = await chrome.scripting.executeScript({
      target:{tabId:source.tab}, func:readBlob, args:[url.href, max]
    });
    if (!frame.result) throw Error(fallback);
    response = await fetch(frame.result);
  } else {
    const origin = url.protocol + '//' + url.hostname + '/*';
    if (!await chrome.permissions.request({origins:[origin]}))
      throw Error('Access declined. You can drop the PDF here instead.');
    response = await fetch(url, {
      credentials: url.origin === new URL(source.site).origin ? 'include' : 'omit',
      cache:'no-store', redirect:'error', signal:AbortSignal.timeout(20000)
    });
  }
  if (!response.ok || !response.body) throw Error(fallback);
  const reader = response.body.getReader();
  const chunks = [];
  let size = 0;
  while (true) {
    const {value, done} = await reader.read();
    if (done) break;
    size += value.length;
    if (size > max) {
      await reader.cancel();
      throw Error('This PDF exceeds the scan size limit.');
    }
    chunks.push(value);
  }
  return new File(chunks, name, {type:'application/pdf'});
}

async function watchSources(select, reset, warn) {
  // Opt-in fallback for encrypted chats: only query the latest completed PDF
  // on demand. Never send a path or download history to the service.
  document.querySelector('#recent').onclick = async () => {
    try {
      const permission = {permissions:['downloads'], origins:['file:///*']};
      if (!await chrome.permissions.request(permission)) return warn('Access declined. Drop a PDF here instead.');
      if (!await chrome.extension.isAllowedFileSchemeAccess())
        return warn('Enable “Allow access to file URLs” in Chrome extension details, or drag the downloaded PDF here.');
      const [item] = await chrome.downloads.search({
        state:'complete', exists:true, filenameRegex:'[.][Pp][Dd][Ff]$', orderBy:['-endTime'], limit:1
      });
      if (!item || item.incognito || item.danger !== 'safe')
        return warn('No eligible PDF found. Drag a trusted file into the panel instead.');
      const path = item.filename.replaceAll('\\','/');
      if (path.startsWith('//')) return warn('Use a local PDF, not a network path.');
      const url = new URL('file:///');
      url.pathname = path.replaceAll('%', '%25');
      const name = path.split('/').pop();
      select(name, 'Latest download · confirm this is your CV', max => fetchFile(null, url, name, max));
    } catch {
      warn('Check the extension’s download permission and Allow access to file URLs, or drag the PDF here.');
    }
  };
  const key = 'review:' + (await chrome.windows.getCurrent()).id;
  async function receive(source) {
    if (!source || Date.now() - source.created > 120000) return;
    await chrome.storage.session.remove(key);
    reset();
    siteOptions(source).catch(() => { siteControl.hidden = true; });
    if (source.protectedFile) return warn(fallback);
    if (!source.url) return;
    try {
      const url = new URL(source.url);
      const local = url.protocol === 'file:' && !url.host && source.site.startsWith('file:') && !source.protectedFile;
      if (!valid(url) && url.protocol !== 'blob:' && !local) return warn(fallback);
      const basename = decodeURIComponent(url.pathname.split('/').pop());
      const name = source.name || (/\.pdf$/i.test(basename) ? basename : 'Attachment.pdf');
      select(name, local ? 'Local PDF' : new URL(url.origin).host, async max => {
        if (local && !await chrome.permissions.request({origins:['file:///*']})) throw Error(fallback);
        try { return await fetchFile(source, url, name, max); }
        catch (error) { throw Error(error instanceof TypeError ? fallback : error.message); }
      });
    } catch { warn(fallback); }
  }
  chrome.storage.session.onChanged.addListener(changes => receive(changes[key]?.newValue));
  receive((await chrome.storage.session.get(key))[key]);
}
