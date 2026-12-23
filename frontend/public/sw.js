// Bump when the allowlist or any of its files changes. Let open tabs finish first.
const prefix = "kundali-public-";
const version = prefix + "v2";
const files = ["/offline.html", "/brand/app-192.png", "/brand/app-512.png", "/brand/mask-512.png"];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(version).then(cache => cache.addAll(files.map(path =>
    new Request(path, { credentials: "omit", cache: "reload", redirect: "error" })
  ))));
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith(prefix) && key !== version) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin ||
      request.headers.has("authorization") || request.headers.has("rsc")) return;

  if (!url.search && files.includes(url.pathname)) {
    event.respondWith(caches.open(version).then(async cache =>
      (await cache.match(url.pathname)) || fetch(request)
    ));
  } else if (request.mode === "navigate" && !url.pathname.startsWith("/api/")) {
    event.respondWith(fetch(request, { cache: "no-store" }).catch(async () =>
      (await (await caches.open(version)).match("/offline.html")) || Response.error()
    ));
  }
});
