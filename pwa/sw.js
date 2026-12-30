// Cache a fixed, public recovery page only. Authenticated URLs never become cache keys.
const cacheName = 'midzi-public-v6'
const offline = '/assets/offline.html'
const files = [offline, '/assets/main.css', '/assets/mark.svg',
  '/assets/dm-sans.woff2', '/assets/fraunces.woff2']

self.addEventListener('install', event => {
  event.waitUntil(caches.open(cacheName).then(cache => cache.addAll(files)))
})
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys()
    await Promise.all(names.filter(name => name.startsWith('midzi-public-') && name !== cacheName)
      .map(name => caches.delete(name)))
    await self.clients.claim()
  })())
})
self.addEventListener('fetch', event => {
  const { request } = event
  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(() => caches.match(offline, { cacheName })))
  } else if (request.method === 'GET' && files.includes(url.pathname)) {
    event.respondWith(fetch(request).catch(() => caches.match(url.pathname, { cacheName })))
  }
})
