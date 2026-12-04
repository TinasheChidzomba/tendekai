/* Keeps the app shell available offline. API calls always go to the network. */
const CACHE = "tendekai-v8";
const SHELL = ["/app", "/", "/login", "/static/styles.css", "/static/site.css", "/static/pattern-navy.svg", "/static/pattern-light.svg", "/static/app.js", "/static/icon.svg", "/manifest.webmanifest",
  "/static/fonts/source-sans-3.woff2", "/static/fonts/caslon-text-400.woff2", "/static/fonts/caslon-display-400.woff2"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api/") || url.pathname.startsWith("/share")) return;
  e.respondWith(fetch(e.request).then((r) => { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return r; })
    .catch(() => caches.match(e.request).then((m) => m || caches.match("/app"))));
});
