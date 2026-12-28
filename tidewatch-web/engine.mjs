// Fixed storage belongs to the module. A completed voyage owns its copy
// of the samples, so a rejected attempt cannot disturb a visible board.
export const WIDTH = 456, HEIGHT = 264, ROW = 216, LIMIT = 512, MAX_BYTES = 4096
const AREA = WIDTH * HEIGHT, ATLAS = 96 * 96, OUTPUT = 512 * 1024
const encoder = new TextEncoder(), decoder = new TextDecoder("utf-8", {fatal: true})

export async function createGame(wasm) {
    const {instance: {exports: api}} = await WebAssembly.instantiate(wasm)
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
        if (data.length > MAX_BYTES) throw new Error("Voyages can use at most 4,096 bytes.")
        bytes(input, data.length).set(data)
        const size = ok(api.tw_open(input, data.length, output, OUTPUT))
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
    let backdrop = -1
    ok(api.tw_icons(sheet, ATLAS))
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
        run, save,
        get memoryBytes() { return api.memory.buffer.byteLength },
        title: i => string(api.tw_title(district(i), output, OUTPUT)),
        demo: i => run(i, string(api.tw_route(district(i), output, OUTPUT))),
        open(data) {
            const {district, orders} = JSON.parse(decoder.decode(checked(data)))
            return run(district, orders)
        },
        paint(voyage, turn, pixels, clock, travel) {
            render(voyage, turn, clock, travel)
            pixels.set(bytes(frame, AREA * 4))
        },
        png(voyage, turn) {
            render(voyage, turn)
            const size = ok(api.tw_png(frame, AREA, output, OUTPUT))
            return bytes(output, size).slice()
        },
        effect(i) {
            const count = ok(api.tw_sound(i, output, 24000))
            const pcm = new Int16Array(api.memory.buffer, output, count)
            return Float32Array.from(pcm, x => x / 32768)
        }
    }
}
