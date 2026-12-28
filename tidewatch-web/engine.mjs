// Fixed storage belongs to the module. A completed voyage owns its copy
// of the samples, so a rejected attempt cannot disturb a visible board.
export const WIDTH = 456, HEIGHT = 264, ROW = 216, LIMIT = 512, MAX_BYTES = 4096
export const MAX_ASSET_BYTES = 1048576, MAX_PACK_BYTES = 324908
const EFFECTS = 6, SLOT = 1 + 24000, BANK = EFFECTS * SLOT
const AREA = WIDTH * HEIGHT, ATLAS = 96 * 96, OUTPUT = 512 * 1024
const encoder = new TextEncoder(), decoder = new TextDecoder("utf-8", {fatal: true})

export async function createGame(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
    // A previous build can play all five solutions and still lack the
    // editor. Reject that combination before the builder saves a page.
    for (const name of ["__wasm_call_ctors", "blood_alloc", "tw_title", "tw_route", "tw_open",
        "tw_explain", "tw_replay", "tw_harbour", "tw_paint", "tw_png", "tw_icons", "tw_sound", "tw_defaults",
        "tw_replace_atlas", "tw_replace_effect", "tw_atlas_png", "tw_effect_wav", "tw_load_pack"]) {
        if (typeof api[name] !== "function")
            throw new Error("Rebuild tidewatch.wasm. Missing export " + name)
    }
    api.__wasm_call_ctors()
    function alloc(bytes) {
        const p = api.blood_alloc(bytes, 16) >>> 0
        if (!p) throw new Error("No room for the harbour.")
        return p
    }
    const input = alloc(MAX_BYTES), output = alloc(OUTPUT), trace = alloc((LIMIT + 1) * ROW)
    const sheet = alloc(ATLAS * 4), bg = alloc(AREA * 4), frame = alloc(AREA * 4)
    const before = alloc(ROW), after = alloc(ROW)
    const bytes = (addr, size) => new Uint8Array(api.memory.buffer, addr, size)
    function ok(n) {
        if (n < 0) throw new Error("Invalid Tidewatch voyage. Choose a legal route in districts 1–5.")
        return n
    }
    const string = size => decoder.decode(bytes(output, ok(size)))
    function district(i) {
        if (!Number.isInteger(i) || i < 0 || i > 4) throw new RangeError("Unknown district.")
        return i
    }
    function checked(data) {
        const length = stage(data, MAX_BYTES, input)
        const size = ok(api.tw_open(input, length, output, OUTPUT))
        return bytes(output, size).slice()
    }
    function run(index, orders = "") {
        district(index)
        if (typeof orders !== "string" || orders.length > LIMIT) throw new Error("Invalid order list.")
        const raw = encoder.encode(orders)
        if (raw.length > LIMIT) throw new Error("Invalid order list.")
        bytes(input, raw.length).set(raw)
        const count = api.tw_replay(index, input, raw.length, trace, (LIMIT + 1) * ROW)
        if (count !== orders.length + 1) throw new Error("That route is blocked.")
        const samples = bytes(trace, count * ROW).slice()
        return {
            district: index, orders, end: count - 1,
            at(turn) {
                if (!Number.isInteger(turn) || turn < 0 || turn >= count) throw new RangeError("Unknown turn.")
                return samples.subarray(turn * ROW, (turn + 1) * ROW)
            }
        }
    }
    function save(voyage) {
        const {district, orders} = voyage
        return checked(encoder.encode(JSON.stringify({tidewatch: 1, district, orders})))
    }
    function effectIndex(i) {
        if (!Number.isInteger(i) || i < 0 || i >= EFFECTS) throw new RangeError("Unknown effect.")
        return i
    }
    // Reserve editing buffers only when the game uses custom assets or the
    // workshop opens. A default voyage should never pay to decode a pack.
    let pack, bank, staged, packSize = 0
    function stage(data, limit, address) {
        if (!(data instanceof Uint8Array)) throw new TypeError("Expected file bytes.")
        // An own length property must never include stale bytes from a prior import.
        const size = Reflect.get(Uint8Array.prototype, "length", data)
        if (!size || size > limit) throw new RangeError("Invalid file size.")
        bytes(address, size).set(data)
        return size
    }
    // A PNG or WAV must live separately while Blood encodes the new pack.
    function stageEdit(data) {
        staged ??= alloc(MAX_ASSET_BYTES)
        return stage(data, MAX_ASSET_BYTES, staged)
    }
    function assetSize(n) {
        if (n <= 0) throw new Error("Invalid Tidewatch asset.")
        return n
    }
    function install(source, size) {
        pack ??= alloc(MAX_PACK_BYTES)
        bank ??= alloc(BANK * 2)
        if (api.tw_load_pack(source, assetSize(size), sheet, ATLAS, bank, BANK) !== 0) {
            throw new Error("Invalid Tidewatch pack.")
        }
        bytes(pack, size).set(bytes(source, size))
        packSize = size
    }
    function resetAssets() {
        install(output, api.tw_defaults(output, MAX_PACK_BYTES))
    }
    function ensurePack() { if (!packSize) resetAssets() }
    ok(api.tw_icons(sheet, ATLAS))
    let backdrop = -1
    function render(voyage, turn, clock = turn * 8, travel = 24) {
        if (backdrop !== voyage.district) {
            ok(api.tw_harbour(district(voyage.district), bg, AREA))
            backdrop = voyage.district
        }
        const current = voyage.at(turn)
        const start = travel === 24 ? current : voyage.at(Math.max(turn - 1, 0))
        bytes(before, ROW).set(start)
        bytes(after, ROW).set(current)
        ok(api.tw_paint(frame, AREA, bg, AREA, sheet, ATLAS, before, ROW, after, ROW, travel, clock))
    }
    return {
        run, save, resetAssets,
        pack() {
            ensurePack()
            return bytes(pack, packSize).slice()
        },
        usePack(data) {
            const size = stage(data, MAX_PACK_BYTES, output)
            install(output, size)
        },
        replaceAtlas(data) {
            const size = stageEdit(data)
            ensurePack()
            install(output, api.tw_replace_atlas(pack, packSize, staged, size, output, MAX_PACK_BYTES))
        },
        replaceEffect(i, data) {
            effectIndex(i)
            const size = stageEdit(data)
            ensurePack()
            install(output, api.tw_replace_effect(pack, packSize, i, staged, size, output, MAX_PACK_BYTES))
        },
        atlasPNG() {
            ensurePack()
            const size = assetSize(api.tw_atlas_png(pack, packSize, output, OUTPUT))
            return bytes(output, size).slice()
        },
        effectWAV(i) {
            ensurePack()
            const size = assetSize(api.tw_effect_wav(pack, packSize, effectIndex(i), output, OUTPUT))
            return bytes(output, size).slice()
        },
        get memoryBytes() { return api.memory.buffer.byteLength },
        title: i => string(api.tw_title(district(i), output, OUTPUT)),
        demo: i => run(i, string(api.tw_route(district(i), output, OUTPUT))),
        open(data) {
            const {district, orders} = JSON.parse(decoder.decode(checked(data)))
            return run(district, orders)
        },
        explain(data, turn) {
            if (arguments.length !== 2 || !Number.isInteger(turn) || turn < 0 || turn >= LIMIT)
                throw new RangeError("Expected a zero-based order index from 0 to 511.")
            const length = stage(data, MAX_BYTES, input)
            const size = api.tw_explain(input, length, turn, output, OUTPUT)
            if (size === -2) throw new RangeError("Missing order at turn " + turn + ".")
            if (size === -3) throw new Error("Turn report overflow.")
            const report = JSON.parse(string(size))
            if (report?.version !== 1) throw new Error("Unknown Tidewatch report version.")
            return report
        },
        paint(voyage, turn, pixels, clock, travel) {
            render(voyage, turn, clock, travel)
            Uint8Array.prototype.set.call(pixels, bytes(frame, AREA * 4))
        },
        png(voyage, turn) {
            render(voyage, turn)
            const size = ok(api.tw_png(frame, AREA, output, OUTPUT))
            return bytes(output, size).slice()
        },
        effect(i) {
            effectIndex(i)
            if (!packSize) {
                const size = ok(api.tw_sound(i, output, SLOT - 1))
                return Float32Array.from(new Int16Array(api.memory.buffer, output, size), x => x / 32768)
            }
            const slot = new Int16Array(api.memory.buffer, bank + i * SLOT * 2, SLOT)
            return Float32Array.from(slot.subarray(1, 1 + slot[0]), x => x / 32768)
        }
    }
}
