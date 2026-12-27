/* Service worker strony (generowany: cd13742f-55fe3639). Zapisuje stronę do pracy offline.
   - strony HTML: najpierw sieć, bez sieci kopia z pamięci podręcznej
   - dane (dane/*), CSS, JS, obrazy: kopia z pamięci, w tle odświeżana (stale-while-revalidate)
   - Leaflet z cdnjs: z pamięci; kafelki mapy nie są zapisywane */
const V = "qbx-cd13742f-55fe3639", PRE = ["./", "mapa/", "rozklady/", "komunikaty/", "ulubione/", "wiecej/", "faq/", "zasoby/style.css?v=cd13742f", "zasoby/app.js?v=cd13742f", "zasoby/logo-znak.png", "zasoby/icon-192.png", "dane/meta.json", "dane/przystanki.json", "dane/kalendarz.json", "dane/komunikaty.json", "dane/swieta.json"], CDN = "qbx-cdn";
self.addEventListener("install", e => { e.waitUntil(caches.open(V).then(c => Promise.all(PRE.map(u => c.add(u).catch(() => {})))).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V && k !== CDN).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
const swr = (req, name) => caches.open(name).then(c => c.match(req).then(hit => {
  const net = fetch(req).then(r => { if (r && r.ok) c.put(req, r.clone()); return r; }).catch(() => hit);
  return hit || net;
}));
self.addEventListener("fetch", e => {
  const req = e.request; if (req.method !== "GET") return;
  const u = new URL(req.url);
  if (u.origin === location.origin) {
    if (req.mode === "navigate") {
      e.respondWith(fetch(req).then(r => { if (r && r.ok) { const cp = r.clone(); caches.open(V).then(c => c.put(req, cp)); } return r; })
        .catch(() => caches.match(req, { ignoreSearch: true }).then(h => h || caches.match("./"))));
      return;
    }
    e.respondWith(swr(req, V)); return;
  }
  if (u.hostname === "cdnjs.cloudflare.com") e.respondWith(swr(req, CDN));
});
