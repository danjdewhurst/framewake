// Browser storage is optional. The portable JSON files also work in contexts
// where file: pages have no storage. Every save reads and writes the same slot
// in one transaction, so two tabs cannot race between validation and commit.
export function levelStore() {
    let opening
    // Kept playtests share the project's transaction and sit beside it under
    // a separate key. An earlier Studio build lists that entry but cannot
    // open or change it.
    const checks = name => ["playtests", name]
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
    async function read(requests) {
        const db = await connect()
        return new Promise((resolve, reject) => {
            const tx = db.transaction("projects")
            const pending = requests(tx.objectStore("projects"))
            tx.onabort = () => reject(new Error("Cannot read the local projects."))
            tx.oncomplete = () => resolve(pending.map(request => request.result))
        })
    }
    async function save(editor, kept, fresh = false) {
        const db = await connect()
        const name = editor.state.name
        const record = {version: kept.version + 1, items: kept.items}
        const ticket = await new Promise((resolve, reject) => {
            const tx = db.transaction("projects", "readwrite", {durability: "strict"})
            const store = tx.objectStore("projects")
            let prepared, problem, number = 0
            tx.onabort = () => reject(problem || new Error("Save interrupted. The previous file is unchanged."))
            tx.oncomplete = () => resolve({at: prepared.at, number})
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
            // A new name replaces a leftover record from a removed project.
            const stored = store.get(checks(name))
            stored.onsuccess = () => {
                if (problem) return
                if (!fresh && (stored.result?.version ?? 0) !== kept.version) {
                    problem = new Error("Another tab changed the kept playtests. Open the project again or save a copy.")
                    return tx.abort()
                }
                if (!record.items.length && !stored.result) return
                store.put(record, checks(name))
                number = record.version
            }
        })
        editor.acknowledge(ticket.at)
        return ticket.number
    }
    return {
        list: async () => (await read(store => [store.getAllKeys()]))[0].filter(key => typeof key === "string"),
        // One transaction, so another tab cannot save between the two reads.
        async read(name) {
            const [file, kept] = await read(store => [store.get(name), store.get(checks(name))])
            return {file, kept}
        },
        save
    }
}
