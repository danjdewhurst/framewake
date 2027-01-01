// One writer per slot. Blood validates both banks and chooses which to replace.
// A browser storage error must never look like an empty slot.
export function slots(api, session) {
    function stage(hex, bank) {
        if (hex === null) return 0
        if (!hex.length || hex.length > 256 || hex.length % 2 || /[^0-9a-f]/.test(hex)) return -1
        for (let i = 0; i < hex.length; i += 2) {
            api.slot_put(session, bank, i / 2, parseInt(hex.slice(i, i + 2), 16))
        }
        return hex.length / 2
    }

    function access(name, action) {
        if (typeof name !== "string" || !/^[a-z][a-z0-9_-]{0,31}$/.test(name)) return false
        const prefix = 'framewake.progress.' + name + '.'
        try {
            // Finish both fallible reads before staging any bytes for Blood.
            const first = localStorage.getItem(prefix + 0)
            const second = localStorage.getItem(prefix + 1)
            if (action === "create" && (first !== null || second !== null)) return false
            const a = stage(first, 0)
            const b = stage(second, 1)
            if (action === "load") {
                const result = api.slot_load(session, a, b)
                if (result < 0) return false
                return result === 1 ? "recovered" : "loaded"
            }
            const bank = api.slot_save(session, a, b)
            if (bank !== 0 && bank !== 1) return false
            const size = api.slot_size(session)
            if (size <= 0 || size > 128) return false
            let hex = ""
            for (let i = 0; i < size; i++) {
                hex += api.slot_byte_at(session, i).toString(16).padStart(2, "0")
            }
            localStorage.setItem(prefix + bank, hex)
            return true
        } catch (error) {
            if (error instanceof DOMException) return false
            throw error
        }
    }

    return {
        load: name => access(name, "load"),
        create: name => access(name, "create"),
        save: name => access(name, "save"),
    }
}
