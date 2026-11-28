const SHELL = "matinale-shell-v14", AUDIO = "audio-v1", FONTS = "matinale-fonts-v1", DATA = "matinale-data-v1";
const FILES = ["./", "index.html", "app.js", "style.css", "manifest.webmanifest", "icons/icon.svg", "icons/icon-192.png", "icons/icon-512.png"];
// La nouvelle version attend que l'utilisateur touche "Recharger" (message SKIP_WAITING) : on ne coupe pas une écoute en cours.
self.addEventListener("install", e => { e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES.map(f => new Request(f, { cache: "reload" }))))); });
self.addEventListener("message", e => { if (e.data && e.data.type === "SKIP_WAITING") self.skipWaiting(); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => ![SHELL, AUDIO, FONTS, DATA].includes(n)).map(n => caches.delete(n)))).then(() => self.clients.claim()));
});
// Les audios téléchargés doivent répondre aux requêtes d'intervalle (Range), sinon le lecteur ne peut pas avancer.
// Un Blob se découpe sans être chargé en mémoire en entier (un épisode fait plusieurs dizaines de Mo).
async function ranged(req, full) {
  const h = req.headers.get("range"), m = h && /bytes=(\d+)-(\d*)/.exec(h); if (!m) return full;
  const blob = await full.blob(), size = blob.size;
  const start = +m[1], end = m[2] ? Math.min(+m[2], size - 1) : size - 1;
  if (start >= size) return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${size}` } });
  return new Response(blob.slice(start, end + 1, "audio/mpeg"), { status: 206, headers: { "Content-Type": "audio/mpeg", "Accept-Ranges": "bytes", "Content-Length": String(end - start + 1), "Content-Range": `bytes ${start}-${end}/${size}` } });
}
self.addEventListener("fetch", e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET") return;
  if (url.hostname.endsWith("googleapis.com") || url.hostname.endsWith("gstatic.com")) {
    e.respondWith(caches.open(FONTS).then(async c => { const hit = await c.match(req); const net = fetch(req).then(r => { c.put(req, r.clone()); return r; }).catch(() => hit); return hit || net; }));
    return;
  }
  if (url.origin !== location.origin) return;
  if (url.pathname.endsWith(".mp3")) {
    e.respondWith((async () => {
      const c = await caches.open(AUDIO), hit = await c.match(url.href);
      return hit ? ranged(req, hit) : fetch(req);
    })());
    return;
  }
  if (url.pathname.includes("/notes/") || url.pathname.includes("/audio/")) {  // données du jour : réseau d'abord
    e.respondWith(fetch(req).then(r => { const cp = r.clone(); caches.open(DATA).then(c => c.put(req, cp)); return r; }).catch(() => caches.match(req)));
    return;
  }
  e.respondWith(fetch(req, { cache: "no-cache" }).then(r => { const cp = r.clone(); caches.open(SHELL).then(c => c.put(req, cp)); return r; }).catch(() => caches.match(req).then(r => r || caches.match("index.html"))));
});
