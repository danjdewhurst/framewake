// Exercise the native CLI with the same FWRU pairs as the Wasm host.
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {existsSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join, resolve} from "node:path"
import {crc32} from "node:zlib"

export function checkTrials(tool, {sample, tape, slower, maximum, unchanged, longer, weaker}) {
    const bin = resolve(tool)
    const cwd = mkdtempSync(join(tmpdir(), "rule trials "))
    const path = name => join(cwd, name)
    const save = (name, data) => writeFileSync(path(name), data)
    const read = name => readFileSync(path(name))
    const call = (status, ...args) => {
        const p = spawnSync(bin, args, {cwd, encoding: "utf8", timeout: 10000, env: {PATH: ""}})
        assert.equal(p.status, status, JSON.stringify([args, p.error, p.signal, p.stderr]))
        if (status) {
            assert.ok(p.stderr.trim())
            assert.equal(p.stdout, "")
        } else {
            assert.equal(p.stderr, "")
        }
        return p.stdout
    }
    const compare = name => JSON.parse(call(0, "--compare", name))
    try {
        save("foundry.fwru", sample)
        assert.deepEqual(compare("foundry.fwru"), {
            compared_through: 409, unmatched_a: 0, unmatched_b: 0,
            input: {tick: 229, mask: 9}, worlds: {first: 230, last: 409, count: 180},
            hp: {boundary: 313, original: 25, retry: 50},
            score: {boundary: 230, original: 0, retry: 100}
        })
        save("extra", longer)
        const edit = ["--retune", "extra", "retry", "229", "damage", "10"]
        assert.equal(call(0, ...edit, "weak shot.fwru"), "")
        assert.deepEqual(read("weak shot.fwru"), weaker)
        assert.deepEqual(compare("weak shot.fwru"), {
            compared_through: 409, unmatched_a: 1, unmatched_b: 0,
            input: {tick: 229, mask: 32}, worlds: {first: 230, last: 409, count: 180},
            hp: {boundary: 313, original: 50, retry: 25},
            score: {boundary: 230, original: 100, retry: 0}
        })
        save("varied", tape)
        call(0, "--retune", "varied", "retry", "117", "speed", "400", "slow")
        assert.deepEqual(read("slow"), slower)
        save("long", maximum)
        call(0, "--retune", "long", "original", "0", "speed", "850", "same")
        assert.deepEqual(read("same"), unchanged)
        assert.deepEqual(compare("same"), {
            compared_through: 18000, unmatched_a: 0, unmatched_b: 0,
            input: null, worlds: null, hp: null, score: null
        })

        // No retry is different from an empty retry.
        const single = Buffer.from(sample.subarray(0, 32 + 409 * 24))
        single.writeUInt32LE(0, 16)
        single.writeUInt32LE(0, 24)
        single.writeUInt32LE(crc32(single.subarray(0, -4)), single.length - 4)
        save("one", single)
        call(1, "--compare", "one")
        call(1, "--retune", "one", "retry", "0", "speed", "400", "out")
        call(0, "--retune", "one", "original", "0", "speed", "1400", "both")
        assert.equal(compare("both").input.mask, 16)
        save("bad", sample.subarray(0, -1))
        save("oversize", Buffer.alloc(maximum.length + 1))
        for (const bad of ["bad", "oversize", "missing", "."]) {
            call(1, "--compare", bad)
            call(1, ...edit.with(1, bad), "out")
        }
        for (const [index, arg, status] of [
            [2, "both", 2], [3, "-1", 2], [3, "410", 1], [3, "18446744073709551616", 2],
            [4, "ammo", 2], [5, "51", 1], [5, "9", 1], [5, "4294967306", 2], [5, "", 2]
        ]) call(status, ...edit.with(index, arg), "out")
        call(2, ...edit)
        call(2, ...edit, "out", "unexpected")
        assert.ok(!existsSync(path("out")))
        symlinkSync("foundry.fwru", path("link"))
        for (const out of ["extra", "foundry.fwru", "link", "."]) call(1, ...edit, out)
        assert.deepEqual(read("extra"), longer)
        assert.deepEqual(read("foundry.fwru"), sample)
        console.log("Native trial files, comparison intervals and refusal cases passed.")
    } finally {
        rmSync(cwd, {recursive: true, force: true})
    }
}
