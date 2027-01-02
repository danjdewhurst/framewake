// Keeps one game on the device. What is there opens at once, and a newer game.html comes with the next
// start. The other files change with a change of this one. A request with a question mark goes to the
// network, so a page can use one to ask for it.
const FILES = ["./", "game.html", "app.webmanifest", "icon.png"]
const NAME = "framewake "+registration.scope
const GAME = new URL("game.html",registration.scope).href
const gave = new Map()

// A server can send another page in its place, such as a login or a note about repairs, and say that
// all is well. An exported game is whole and may start WebAssembly.
async function good(url, r) {
    if (r.status !== 200 || r.redirected) return false
    if (url !== GAME) return (await r.clone().arrayBuffer()).byteLength > 0
    const text = await r.clone().text()
    return text.includes("'wasm-unsafe-eval'") && /<\/html>\s*(<!--[^>]*-->\s*)?$/.test(text)
}
addEventListener("install",e => e.waitUntil((async () => {
    const all = await Promise.all(FILES.map(async f => {
        const url = new URL(f,registration.scope).href, r = await fetch(url,{cache:"no-cache"})
        if (!await good(url,r)) throw Error(f+" is not there, or it is another page.")
        return [url,r]
    }))
    const cache = await caches.open(NAME)
    for (const [url,r] of all) await cache.put(url,r)
    await skipWaiting()
})()))
addEventListener("activate",e => e.waitUntil(clients.claim()))
addEventListener("fetch",e => {
    const url = new URL(e.request.url)
    url.hash = ""
    if (e.request.method !== "GET" || url.search || !FILES.some(f => new URL(f,registration.scope).href === url.href)) return
    e.respondWith((async () => {
        const cache = await caches.open(NAME), kept = await cache.match(url.href)
        if (e.resultingClientId) gave.set(e.resultingClientId,!!kept)
        if (!kept) return fetch(e.request)
        if (url.href === GAME) e.waitUntil(fetch(GAME,{cache:"no-cache"}).then(async r => { if (await good(GAME,r)) await cache.put(GAME,r) }).catch(() => {}))
        return kept
    })())
})
// A page can ask if it is the one that was kept. Without an answer in the map nobody knows.
addEventListener("message",e => { if (e.data === "kept?") e.ports[0]?.postMessage(gave.get(e.source?.id) ?? null) })
