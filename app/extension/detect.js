// Run in an isolated world on the top-level document only. No message bodies or cookies.
(() => {
  if (globalThis.trapCheckLoaded) return;
  globalThis.trapCheckLoaded = true;
  const attached = new WeakMap();
  const isWhatsApp = location.hostname === 'web.whatsapp.com';
  const isMail = location.hostname === 'mail.google.com';
  const isSlack = location.hostname.endsWith('.slack.com');
  const targets = ['a[href]', '[download_url]', 'embed[type="application/pdf"]', '[data-file-url]'];
  if (isWhatsApp || isMail || isSlack || /outlook\.|teams\.|web\.telegram\./.test(location.hostname)) {
    targets.push('[title$=".pdf" i]', '[aria-label*=".pdf" i]', '[data-testid="document-title"]',
                 '[data-testid="document-thumb"]', '[data-testid="file_name"]');
  }
  if (isWhatsApp) targets.push('span[dir="auto"]');

  function identify(node) {
    const spec = node.getAttribute('download_url') || '';
    const gmail = /^application\/pdf:(.*?):((?:https?:|blob:).+)$/i.exec(spec);
    const link = node.closest('a[href]') || node.querySelector('a[href]');
    const raw = gmail?.[2] || node.getAttribute('data-file-url') || link?.href || node.src;
    const name = gmail?.[1] || link?.download || node.title ||
      node.getAttribute('aria-label') || node.innerText?.trim().slice(0, 160) || '';
    if (!gmail && !/\.pdf(?:$|[\s?#])/i.test(name + ' ' + (raw || '')) &&
        node.type !== 'application/pdf') return;
    let url = '';
    if (raw) {
      try {
        const parsed = new URL(raw, location.href);
        if (['https:', 'http:', 'blob:'].includes(parsed.protocol) && !parsed.username && !parsed.password)
          url = parsed.href;
      } catch { /* An inaccessible attachment still gets a manual review option. */ }
    }
    return { name: /\.pdf$/i.test(name) ? name.slice(0, 160) : '', url };
  }

  function decorate(node) {
    // WhatsApp also renders plain message text in spans. Only consider file-like
    // labels inside a document control, never a message that just mentions a PDF.
    if (isWhatsApp && node.matches('span[dir="auto"]') &&
        (!node.closest('[role="button"],button,[data-testid*="document"],a') ||
         !/\.pdf$/i.test(node.textContent.trim()))) return;
    const anchor = node.closest('[download_url],a[href]') || node;
    if (!anchor.parentElement || attached.get(anchor)?.isConnected || !identify(anchor)) return;
    const holder = document.createElement('span');
    const shadow = holder.attachShadow({mode: 'closed'});
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = '✓  Scan CV';
    button.title = 'Review with CV TrapCheck';
    button.style.cssText = 'background:#231337;color:#dcc2ff;border:1px solid #74518e;border-radius:7px;padding:5px 9px;margin:3px;cursor:pointer;font:600 12px system-ui;white-space:nowrap';
    button.onclick = event => {
      event.preventDefault();
      event.stopPropagation();
      const selection = identify(anchor);
      if (event.isTrusted && selection && chrome.runtime?.id)
        chrome.runtime.sendMessage({type:'attachment', ...selection});
    };
    shadow.append(button);
    anchor.after(holder);
    attached.set(anchor, holder);
  }

  const selector = targets.join(',');
  function inspect(root) {
    if (root.matches?.(selector)) decorate(root);
    root.querySelectorAll(selector).forEach(decorate);
  }
  inspect(document);
  new MutationObserver(changes => {
    for (const change of changes) {
      if (change.type === 'attributes' && change.target.matches(selector)) decorate(change.target);
      for (const node of change.addedNodes) if (node.nodeType === 1) inspect(node);
    }
  }).observe(document.body, {childList:true, subtree:true, attributes:true,
    attributeFilter:['href','download_url','data-file-url','title','aria-label']});
})();
