// The compiled module owns simulation, validation, painting and comparison.
// Its arena can grow during any call. Never cache a view across calls.
export const LIMIT = 36000, BYTES = 262144, WIDTH = 480, HEIGHT = 270
const STRIDE = 13, PIXELS = WIDTH * HEIGHT, OUTPUT = 1200000
const encode = new TextEncoder(), decode = new TextDecoder("utf-8", {fatal: true})

export async function createEngine(wasm) {
    const {instance: {exports: fw}} = await WebAssembly.instantiate(wasm)
    fw.__wasm_call_ctors()
    const alloc = size => {
        const ptr = fw.blood_alloc(size, 16) >>> 0
        if (!ptr) throw new Error("Cannot allocate the engine workspace.")
        return ptr
    }
    // All fixed allocations live exactly as long as the module instance.
    const source = alloc(2 * BYTES + 2048), second = alloc(BYTES), output = alloc(OUTPUT)
    const capacity = 1 + STRIDE * (LIMIT + 1)
    const poses = alloc(capacity * 4), current = alloc(STRIDE * 4)
    let trialPoses // The standalone player never needs a second replay buffer.
    const pixels = alloc(PIXELS * 4), overlay = alloc(PIXELS * 4), carry = alloc(16)
    const bytes = (ptr, n) => new Uint8Array(fw.memory.buffer, ptr, n)
    const words = (ptr, n) => new Int32Array(fw.memory.buffer, ptr, n)
    function ok(n) {
        if (n < 0) throw new Error("Invalid scene, movement rules or recording. The previous run is unchanged.")
        return n
    }
    function put(data, address = source) {
        if (data.length > BYTES) throw new Error("Recordings can be at most 262,144 bytes.")
        bytes(address, data.length).set(data)
        return data.length
    }
    const pack = doc => encode.encode(JSON.stringify(doc))
    const result = size => JSON.parse(decode.decode(bytes(output, ok(size))))
    // A jump consumes both counters. The following pose cannot tell us
    // which button and counters actually caused it.
    const played = new WeakMap()
    function scene(doc) {
        return pack({...doc, inputs: []})
    }
    function sample(row, address = current) {
        if (row.length !== STRIDE) throw new RangeError("Invalid sample.")
        words(address, STRIDE).set(row)
    }
    function run(doc, live = false) {
        const packed = pack(doc)
        const count = ok(fw.fw_simulate(source, put(packed), poses, capacity))
        return fromRows(doc, poses, count, live)
    }
    function fromRows(doc, address, count, live = false) {
        const data = words(address, 1 + count * STRIDE)
        const rows = live ? new Int32Array((LIMIT + 1) * STRIDE) : data.slice(1)
        if (live) rows.set(data.subarray(1))
        const inputs = new Uint8Array(3 * (live ? LIMIT : count - 1))
        function remember(i, mask) {
            inputs[3*i] = mask
            inputs[3*i + 1] = rows[i*STRIDE + 10]
            inputs[3*i + 2] = rows[i*STRIDE + 11]
        }
        for (let i = 0; i < count - 1; ++i) remember(i, doc.inputs[i])
        const take = {
            doc, scene: scene(doc), end: count - 1, slip: data[0],
            at(i) {
                if (!Number.isInteger(i) || i < 0 || i > this.end) throw new RangeError("Unknown boundary.")
                return rows.subarray(i * STRIDE, (i + 1) * STRIDE)
            },
            append(mask) {
                if (!live || ended(this, this.end, true) ||
                    !Number.isInteger(mask) || mask < 0 || mask > 7) return false
                const previous = this.at(this.end)
                sample(previous)
                const slipped = ok(fw.fw_step(source, put(this.scene), current, STRIDE, mask, poses, STRIDE))
                const next = words(poses, STRIDE)
                if (this.slip === -1 && slipped) this.slip = this.end
                doc.inputs.push(mask)
                remember(this.end, mask)
                rows.set(next, ++this.end * STRIDE)
                return true
            }
        }
        played.set(take, inputs)
        return take
    }
    function compare(operation, a, b) {
        const left = put(pack(a)), right = put(pack(b), second)
        return result(operation(source, left, second, right, output, OUTPUT))
    }
    function putProject(data) {
        if (data.length > 2 * BYTES + 2048) throw new Error("The project exceeds the file size limit.")
        bytes(source, data.length).set(data)
        return data.length
    }
    function prepared(a, b, report) {
        const {common_through, unmatched_a, unmatched_b} = report.samples
        return {
            left: fromRows(a, poses, common_through + unmatched_a + 1),
            right: fromRows(b, trialPoses, common_through + unmatched_b + 1),
            report
        }
    }
    function ended(run, boundary, live) {
        return !!fw.fw_ended(boundary, run.at(boundary)[6], run.end, Number(live))
    }
    function resetClock() { bytes(carry, 16).fill(0) }
    resetClock()
    return {
        ended,
        finish({side, tick}, keep, boundary) {
            return result(fw.fw_finish(Number(side === "trial"), tick, Number(keep), boundary, output, OUTPUT))
        },
        press: (held, pending, mask, pulse) => fw.fw_press(held, pending, mask, Number(pulse)),
        consume: fw.fw_consume,
        history({cursor, last, saved}, action) {
            const command = ["edit", "undo", "redo", "save"].indexOf(action)
            const size = ok(fw.fw_history(cursor, last, saved, command, output, OUTPUT))
            return size ? result(size) : null
        },
        projectName(text) {
            if (typeof text !== "string") throw new Error("Invalid project name.")
            const name = text.trim()
            // TextEncoder silently replaces unpaired UTF-16 surrogates.
            if (/[\ud800-\udfff]/u.test(name) || fw.fw_name(source, put(encode.encode(name))) < 0)
                throw new Error("Use a project name of 1 to 60 characters.")
            return name
        },
        clip(file) {
            const data = file instanceof Uint8Array ? file : pack({clip: file})
            const n = fw.fw_clip(source, putProject(data), output, OUTPUT)
            if (n < 0) throw new Error("Invalid clip. Check trim, camera positions and key order.")
            return result(n)
        },
        camera(keys, tick, follow) {
            if (!keys.length) return follow
            const i = keys.findIndex(key => key.tick >= tick)
            if (i === -1) return keys.at(-1).x
            if (!i) return keys[0].x
            const a = keys[i-1], b = keys[i]
            return ok(fw.fw_camera(tick, a.tick, a.x, b.tick, b.x, Number(b.cut)))
        },
        clipFrame(index, count) {
            const n = ok(fw.fw_clip_frame(pixels, PIXELS, index, count, output, OUTPUT))
            return bytes(output, n).slice()
        },
        saveProject(state, view, boundary, originalEnd, trialEnd) {
            if (typeof view !== "string" || boundary !== (boundary >>> 0) ||
                fw.fw_selection(source, put(encode.encode(view)), boundary, originalEnd, trialEnd) < 0)
                throw new RangeError("Unknown recording or boundary.")
            return pack({framewake_studio: 1, ...state, view, boundary})
        },
        get memoryBytes() { return fw.memory.buffer.byteLength },
        demo: () => result(fw.fw_demo(output, OUTPUT)),
        open: data => result(fw.fw_normalize(source, put(data), output, OUTPUT)),
        openProject: data => result(fw.fw_project(source, putProject(data), output, OUTPUT)),
        prepareProject(data) {
            const size = putProject(data)
            trialPoses ??= alloc(capacity * 4)
            const [project, report] = result(fw.fw_prepare_project(source, size, poses, capacity,
                                                                  trialPoses, capacity, output, OUTPUT))
            return {project, ...prepared(project.original, project.trial, report)}
        },
        save(doc) {
            const size = ok(fw.fw_normalize(source, put(pack(doc)), output, OUTPUT))
            return bytes(output, size).slice()
        },
        run: doc => run(doc),
        live(doc, boundary = 0) {
            if (!Number.isInteger(boundary) || boundary < 0 || boundary > doc.inputs.length)
                throw new RangeError("Invalid starting boundary.")
            const branch = run({...doc, inputs: doc.inputs.slice(0, boundary)}, true)
            if (branch.end !== boundary) throw new RangeError("The run ended before this boundary.")
            return branch
        },
        edit(doc, edits) {
            const n = put(pack(doc)), m = put(pack({version: 1, edits}), second)
            const size = fw.fw_edit(source, n, second, m, output, OUTPUT)
            if (size < 0) throw new Error("Edit rejected. Check the bounds, floor support and clearance.")
            return result(size)
        },
        compare: (a, b) => compare(fw.fw_compare, a, b),
        compareAll: (a, b) => compare(fw.fw_compare_all, a, b),
        prepare(a, b) {
            const left = put(pack(a)), right = put(pack(b), second)
            trialPoses ??= alloc(capacity * 4)
            const report = result(fw.fw_prepare(source, left, second, right, poses, capacity,
                                                trialPoses, capacity, output, OUTPUT))
            return prepared(a, b, report)
        },
        explain(run, tick) {
            if (!Number.isInteger(tick) || tick < 0 || tick >= LIMIT || tick >= run.end)
                throw new RangeError("Unknown played tick.")
            const mask = run.doc.inputs[tick]
            const inputs = played.get(run), start = run.at(tick)
            if (!inputs || mask !== inputs[3*tick] ||
                start[10] !== inputs[3*tick + 1] || start[11] !== inputs[3*tick + 2])
                throw new RangeError("The input or jump counters changed. Replay the recording.")
            sample(start)
            sample(run.at(tick + 1), poses)
            return result(fw.fw_explain(source, put(run.scene), current, STRIDE, poses, STRIDE,
                                        tick, mask, output, OUTPUT))
        },
        paint(run, i, target, camera = run.at(i)[7]) {
            sample(run.at(i))
            ok(fw.fw_frame(source, put(run.scene), current, STRIDE, i, camera, pixels, PIXELS))
            target.set(bytes(pixels, PIXELS * 4))
        },
        actor(run, i, target, camera) {
            sample(run.at(i))
            ok(fw.fw_actor(source, put(run.scene), current, STRIDE, i, camera, overlay, PIXELS))
            target.set(bytes(overlay, PIXELS * 4))
        },
        png() {
            const n = ok(fw.fw_png(pixels, PIXELS, output, OUTPUT))
            return bytes(output, n).slice()
        },
        archive(doc) {
            const n = ok(fw.fw_archive(source, put(pack(doc)), output, OUTPUT))
            return bytes(output, n).slice()
        },
        recipe(index) {
            return result(fw.fw_recipe(index, output, OUTPUT))
        },
        sound(index) {
            const n = ok(fw.fw_sound(index, output, 17408))
            return Float32Array.from(new Int16Array(fw.memory.buffer, output, n), value => value / 32768)
        },
        resetClock,
        ticks(elapsedNanos) {
            if (!Number.isSafeInteger(elapsedNanos) || elapsedNanos < 0) throw new RangeError("Invalid time.")
            return ok(fw.fw_clock(carry, 2, BigInt(elapsedNanos)))
        }
    }
}
