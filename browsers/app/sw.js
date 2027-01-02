// Keeps one game on the device. What is there opens at once, and a newer page comes with the next
// start. A request with a question mark is never kept, so a page can use one to ask for the network.
const FILES = ["./", "game.html", "app.webmanifest", "icon.png"]
const NAME = "framewake "+registration.scope
addEventListener("install",e => e.waitUntil(caches.open(NAME).then(c => c.addAll(FILES)).then(() => skipWaiting())))
addEventListener("activate",e => e.waitUntil(clients.claim()))
addEventListener("fetch",e => {
    const url = new URL(e.request.url)
    if (e.request.method !== "GET" || url.search || !FILES.some(f => new URL(f,registration.scope).href === url.origin+url.pathname)) return
    e.respondWith(caches.open(NAME).then(async cache => {
        const fresh = fetch(e.request.url,{cache:"no-cache"}).then(async r => { if (r.ok) await cache.put(url.href,r.clone()); return r })
        const kept = await cache.match(url.href)
        if (!kept) return fresh
        e.waitUntil(fresh.catch(() => {}))
        return kept
    }))
})
