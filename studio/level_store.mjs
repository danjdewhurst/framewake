// Browser storage is optional. The portable JSON files also work in contexts
// where file: pages have no storage. Every save reads and writes the same slot
// in one transaction, so two tabs cannot race between validation and commit.
export function levelStore() {
    let opening
    function connect() {
        if (opening) return opening
        opening = new Promise((resolve, reject) => {
            const request = indexedDB.open("Framewake Studio", 1)
            request.onupgradeneeded = () => request.result.createObjectStore("projects")
            request.onerror = () => reject(request.error)
            request.onsuccess = () => {
                const db = request.result
                db.onversionchange = () => { db.close(); opening = null }
                // Clearing site data closes the connection without a version
                // change. Open a new one for the next read or save.
                db.onclose = () => { opening = null }
                resolve(db)
            }
        }).catch(() => {
            opening = null
            throw new Error("Local storage is unavailable. Download your project to keep it.")
        })
        return opening
    }
    async function read(name) {
        const db = await connect()
        return new Promise((resolve, reject) => {
            const store = db.transaction("projects").objectStore("projects")
            const request = name === undefined ? store.getAllKeys() : store.get(name)
            request.onerror = () => reject(new Error("Cannot read the local projects."))
            request.onsuccess = () => resolve(request.result)
        })
    }
    async function save(editor) {
        const db = await connect()
        const name = editor.state.name
        const ticket = await new Promise((resolve, reject) => {
            const tx = db.transaction("projects", "readwrite", {durability: "strict"})
            const store = tx.objectStore("projects")
            let prepared, problem
            tx.onabort = () => reject(problem || new Error("Save interrupted. The previous file is unchanged."))
            tx.oncomplete = () => resolve(prepared)
            const prior = store.get(name)
            prior.onsuccess = () => {
                try {
                    prepared = editor.prepare(prior.result)
                    store.put(prepared.text, name)
                } catch (error) {
                    problem = prior.result === undefined && editor.state.stored
                        ? new Error("The earlier save is gone from this browser. Save a copy under a new name.")
                        : error
                    tx.abort()
                }
            }
        })
        editor.acknowledge(ticket.at)
    }
    return {list: () => read(), read, save}
}
