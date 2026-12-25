// Installed web app: the OS can send a PDF via Open with or Share.
async function watchSources(select, reset, warn) {
  const manifest = document.createElement('link');
  manifest.rel = 'manifest';
  manifest.href = './manifest.webmanifest';
  document.head.append(manifest);
  if ('serviceWorker' in navigator)
    navigator.serviceWorker.register('./sw.js').catch(() => warn('Sharing unavailable. Open a PDF here instead.'));
  if ('launchQueue' in window) {
    window.launchQueue.setConsumer(async launch => {
      if (!launch.files.length) return;
      try {
        const file = await launch.files[0].getFile();
        select(file.name, 'Open with', () => file);
      } catch { warn('File access was denied. Choose the file again.'); }
    });
  }
  const shared = document.querySelector('#shared');
  if (shared) {
    const data = shared.dataset.bytes;
    const name = decodeURIComponent(shared.dataset.name);
    shared.remove();
    select(name, 'Shared PDF', async () => new File([await (await fetch(data)).blob()], name));
  }
}
