// Courtside Edge: network first, so the board and picks are always fresh; the saved copy is only for when there is no signal
const C="ce-v2";
self.addEventListener("install",e=>{ self.skipWaiting(); e.waitUntil(caches.open(C).then(c=>c.addAll(["./","index.html","manifest.webmanifest","icons/icon-192.png"])).catch(()=>{})); });
self.addEventListener("activate",e=>{ e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim())); });
self.addEventListener("fetch",e=>{ const r=e.request; if(r.method!=="GET"||new URL(r.url).origin!==location.origin) return;
  e.respondWith(fetch(r,{cache:"no-cache"}).then(res=>{ if(res.ok&&!/\/data\//.test(r.url)){ const cp=res.clone(); caches.open(C).then(c=>c.put(r,cp)).catch(()=>{}); } return res; }).catch(()=>caches.match(r).then(m=>m||caches.match("index.html")))); });
