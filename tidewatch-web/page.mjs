// Export from the original page source, never the live DOM. The same shell
// is included once on each export so copies can be edited again offline.
export function decode64(value) {
    return Uint8Array.from(atob(value), c => c.charCodeAt(0))
}

export function encode64(bytes) {
    let s = ""
    for (let i = 0; i < bytes.length; i += 8192)
        s += String.fromCharCode(...bytes.subarray(i, i + 8192))
    return btoa(s)
}

export function gamePage(source, wasm, pack) {
    const page = new TextDecoder("utf-8", {fatal: true}).decode(decode64(source))
    return page.replace("@@TEMPLATE@@", source).replace("@@WASM@@", wasm).replace("@@ART@@", pack)
}
