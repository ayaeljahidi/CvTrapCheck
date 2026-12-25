// Keep a shared PDF in the navigation response, not on disk or on the server.
self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method === 'POST' && new URL(request.url).pathname === '/companion/share')
    event.respondWith(openShared(request));
});

async function openShared(request) {
  const file = (await request.formData()).get('file');
  if (!(file instanceof File) || file.size > 20 * 1024 * 1024)
    return new Response('Share one PDF up to 20 MB.', {status:400});
  const bytes = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file.slice(0, file.size, 'application/pdf'));
  });
  const html = await (await fetch('/companion/index.html')).text();
  const tag = '<template id="shared" data-name="' + encodeURIComponent(file.name) +
              '" data-bytes="' + bytes + '"></template>';
  return new Response(html.replace('</body>', tag + '</body>'), {
    headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}
  });
}
