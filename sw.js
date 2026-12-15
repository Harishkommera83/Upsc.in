const CACHE_NAME = 'upsc-lbsnaa-v35';
const ASSETS = ['./', './index.html', './manifest.json', './icon-192.png', './icon-512.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS)));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  if (event.request.url.includes('generativelanguage.googleapis.com') || event.request.url.includes('rss2json') || event.request.url.includes('allorigins')) {
    return;
  }
  const isDailyPrebuilt =
    event.request.url.includes('daily_radio.json') ||
    event.request.url.includes('daily_radio.mp3') ||
    event.request.url.includes('daily_prelims.json');
  event.respondWith(
    fetch(event.request)
      .then((res) => {
        if (res && res.status === 200 && event.request.method === 'GET') {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
        }
        return res;
      })
      .catch(() => caches.match(event.request, isDailyPrebuilt ? { ignoreSearch: true } : undefined))
  );
});
