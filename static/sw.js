const CACHE_NAME = "spider-tracker-v1";
const PRECACHE_URLS = [
  "/static/style.css",
  "/static/app.js",
  "/static/index.html",
  "/static/images/spider-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_URLS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  const currentCache = [CACHE_NAME];
  event.waitUntil(
    caches.keys().then((keys) => {
      return keys.filter((key) => !currentCache.includes(key));
    }).then((keysToDelete) => {
      return Promise.all(
        keysToDelete.map((key) => caches.delete(key))
      );
    })
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  event.respondWith(
    caches.match(event.request).then((cachedResponse) => {
      if (cachedResponse) return cachedResponse;
      return fetch(event.request);
    })
  );
});