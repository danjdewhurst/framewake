import assert from "node:assert/strict"
import {execFileSync, spawnSync} from "node:child_process"
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {join} from "node:path"

const file = data => Buffer.from(JSON.stringify(data) + "\n")

export function checkRetries(compare, demo) {
    const dir = mkdtempSync(join(tmpdir(), "ledge-retry-"))
    const source = join(dir, "saved jump.json"), output = join(dir, "retry.json")
    const run = (...args) => execFileSync(demo, args, {timeout: 5000})
    function rejects(...args) {
        const result = spawnSync(demo, args, {timeout: 5000})
        assert.equal(result.status, 1, args.join(" "))
        assert.equal(result.stdout.length, 0)
    }
    try {
        for (const [width, press, rule, value] of [
            [13, 13, "grace", 1], [13, 11, "buffer", 1], [13, 12, "buffer", 0],
            [28, 18, "grace", 6], [1, 7, "buffer", 6], [19, 7, "grace", 2],
        ]) {
            const input = file(compare(width, press))
            writeFileSync(source, input)
            assert.deepEqual(run("--reopen", source), input)
            const a = compare.reopen(input)
            const trial = compare.retry(input, rule, value)
            const bytes = run("--retry", source, rule, String(value))
            assert.deepEqual(trial.original, a.trial)
            assert.deepEqual(trial.change, {rule, ticks: value})
            assert.equal(trial.trial_rules[rule], value)
            assert.equal(trial.compared_through, 22)
            assert.deepEqual(file(trial), bytes)
            writeFileSync(output, bytes)
            assert.deepEqual(run("--reopen", output), bytes)
            assert.deepEqual(compare.reopen(bytes), trial)
            const other = rule === "grace" ? "buffer" : "grace"
            const fresh = compare.retry(input, other, 2)
            assert.deepEqual(compare.retry(bytes, other, 2), fresh)
            assert.deepEqual(run("--retry", output, other, "2"), file(fresh))
            assert.deepEqual(readFileSync(source), input)
            assert.deepEqual(readFileSync(output), bytes)
        }
        for (const bad of [-1, 1.1, NaN, Infinity, 7, 2 ** 32 + 1, 1n, "1", true])
            assert.throws(() => compare.retry(readFileSync(source), "grace", bad), RangeError)
        for (const [rule, ticks] of [["gravity", "1"], ["buffer", "7"], ["grace", "-1"], ["grace", "4294967297"]])
            rejects("--retry", source, rule, ticks)
        assert.throws(() => compare.retry(readFileSync(source), "unknown", 1), RangeError)
        rejects("--reopen", join(dir, "missing"))
        rejects("--reopen", dir)
        rejects("--retry", source, "buffer")
        // Surround a valid report with allowed whitespace. Only the final
        // byte makes the second file invalid.
        const compact = file(compare(13, 11))
        const padded = Buffer.concat([compact, Buffer.alloc(16384 - compact.length, 32)])
        writeFileSync(source, padded)
        assert.deepEqual(run("--reopen", source), compact)
        assert.deepEqual(file(compare.reopen(padded)), compact)
        assert.deepEqual(run("--retry", source, "buffer", "1"), file(compare.retry(padded, "buffer", 1)))
        const oversized = Buffer.concat([padded, Buffer.from(" ")])
        const badPose = compare(13, 13)
        badPose.original.boundaries[9].velocity.x++
        const badEvidence = compare.retry(file(compare(13, 13)), "grace", 1)
        badEvidence.different--
        const badVersion = {...badEvidence, different: badEvidence.different + 1, jump_rule: 2}
        for (const bytes of [file(badPose), file(badEvidence), file(badVersion),
                             Buffer.from([255]), Buffer.alloc(0), oversized,
                             Buffer.from("{}"), file(compare(13, 12)).subarray(0, 1000)]) {
            writeFileSync(source, bytes)
            rejects("--reopen", source)
            rejects("--retry", source, "grace", "1")
            assert.throws(() => compare.reopen(bytes))
            assert.throws(() => compare.retry(bytes, "grace", 1))
            assert.deepEqual(readFileSync(source), bytes)
        }
        assert.deepEqual(file(compare.reopen(readFileSync(output))), readFileSync(output))
        console.log("Saved jumps, rule changes, independent retries and file rejection passed.")
    } finally {
        rmSync(dir, {recursive: true, force: true})
    }
}
