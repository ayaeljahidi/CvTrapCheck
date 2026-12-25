// Only contact the panel on a user action. File contents never enter extension storage.
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => chrome.contextMenus.create({
    id: 'inspect', title: 'Review PDF with CV TrapCheck', contexts: ['link', 'page', 'frame']
  }));
});

function openReview(tab, url, name = '', protectedFile = false) {
  if (!tab?.id) return;
  chrome.sidePanel.open({ windowId: tab.windowId }).catch(console.warn);
  const key = 'review:' + tab.windowId;
  const source = { tab: tab.id, site: (tab.url || 'about:blank').split(/[?#]/)[0], name, protectedFile,
                   url, created: Date.now() };
  chrome.storage.session.set({ [key]: source });
}

chrome.contextMenus.onClicked.addListener((info, tab) => {
  openReview(tab, info.linkUrl || info.frameUrl || tab.url);
});
chrome.action.onClicked.addListener(tab => {
  const pdf = /\.pdf(?:[?#]|$)/i.test(tab.url || '') || /\.pdf$/i.test(tab.title || '');
  openReview(tab, pdf ? tab.url : '');
  if (!pdf && /^https?:/.test(tab.url || '')) {
    chrome.scripting.executeScript({target: {tabId: tab.id}, files: ['detect.js']}).catch(() => {});
  }
});
chrome.runtime.onMessage.addListener((message, sender) => {
  if (message.type !== 'attachment' || !sender.tab || sender.frameId !== 0) return;
  // Use the content script's own origin even when tabs permission is absent.
  openReview({...sender.tab, url: sender.url}, message.url, message.name, !message.url);
});
chrome.windows.onRemoved.addListener(id => chrome.storage.session.remove('review:' + id));
