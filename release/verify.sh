#!/bin/bash
# Run only against trusted local output. This executes the packaged programs.
set -euo pipefail
profile=()
if [[ ${1-} == --2d ]]; then profile=(--2d); shift; fi
[[ $# == 1 ]] || { echo "usage: $0 [--2d] DIRECTORY" >&2; exit 1; }
# A trailing newline is part of the directory name. Match the caller's
# download even when another directory differs by that one byte.
IFS= read -r -d '' out < <(realpath -ez -- "$1")
PATH=$(python3 -c 'import os; print(os.pathsep.join(os.path.join(os.getcwd(), p) for p in os.get_exec_path()))')
IFS= read -r -d '' TMPDIR < <(realpath -ez -- "${TMPDIR:-/tmp}")
export TMPDIR GIT_NO_REPLACE_OBJECTS=1 GIT_NO_LAZY_FETCH=1
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
package=framewake-linux-x86_64

# A second invocation must refuse even an empty existing directory.
mkdir "$tmp/existing"
if bash release/build.sh "${profile[@]}" "$tmp/existing" 2>"$tmp/error"; then exit 1; fi
grep -q 'destination already exists' "$tmp/error"
test -z "$(ls -A "$tmp/existing")"

(
    cd "$out"
    extra=()
    if (( ! ${#profile[@]} )); then extra=("$package/skyhook"); fi
    printf '%s\n' SHA256SUMS crossing.html far-lantern.mote firefly-assist.json firefly.html "$package.tar.gz" \
        framewake.html ledges.html mote.html motion.html tidewatch.html windpost.html |
        diff - <(LC_ALL=C ls -A1)
    sha256sum framewake.html crossing.html tidewatch.html firefly.html windpost.html mote.html ledges.html motion.html \
        "$package.tar.gz" firefly-assist.json far-lantern.mote | diff SHA256SUMS -
    sha256sum -c SHA256SUMS
    printf '%s\n' "$package"/{,LICENSE,README.md,blood/,blood/LICENSE,blood/THIRD-PARTY-NOTICES.md,blood/UNICODE-LICENSE.txt} \
        "$package"/{climb.json,compare.md,crossing-player,default.twap,demo.keys,draw-tiles.md,dusk.wpap,edits.md,fall.fwmr,fall.json,firefly,firefly-player,framewake,glide.json} \
        "$package"/{grace.fwpr,gull-haven.json,gull-haven.png,harbour.json,jump.fw.json,jump.png,ledges-contact.png,ledges-phone.png,ledges-retry.png} \
        "$package"/{logbook,motion,movement.md,original.fwpr,original.fwtm,paddle.wav} \
        "$package"/{post,recordings.md,repaired.fwtm,resize-after.png,resize-before.png,sheets.md} "${extra[@]}" "$package/thorn.png" \
        "$package"/{tidewatch-player,tidewatch.png,tile-archive.md,tile-history.md,tiles.md,wake,windpost-player} |
        diff - <(tar -tzf "$package.tar.gz")
    tar -xzf "$package.tar.gz" -C "$tmp"
)
pkg=$tmp/$package
cmp LICENSE "$pkg/LICENSE"
commit=$(git rev-parse HEAD)
source_url=https://github.com/danjdewhurst/framewake/blob/$commit
{
    if (( ${#profile[@]} )); then
        # Omit the final experimental section and its preceding blank line.
        sed '/^## Experimental 3D$/,$d' release/linux.md | sed '$d'
    else
        cat release/linux.md
    fi | sed 's|](\.\./docs/|](|g'
    printf '\n[Source revision %s](%s/README.md)\n' "$commit" "$source_url"
} | cmp - "$pkg/README.md"
python3 release/check_guides.py "$pkg"
for file in compare.md draw-tiles.md edits.md movement.md recordings.md sheets.md tile-archive.md tile-history.md tiles.md; do
    grep -Fq "](../docs/$file)" release/linux.md
    grep -Fq "]($file)" "$pkg/README.md"
    sed "s|](\\.\\./|]($source_url/|g" "docs/$file" | cmp - "$pkg/$file"
done
for file in resize-{before,after}.png ledges-{contact,phone,retry}.png; do cmp "docs/$file" "$pkg/$file"; done
blood=$(dirname "$(realpath "$(command -v blood)")")
for file in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
    cmp "$blood/$file" "$pkg/blood/$file"
done

if (( ${#profile[@]} )); then
    # A full generator renamed to framewake passes the same 2D game checks.
    if ! timeout 15 env -i PATH= "$pkg/framewake" --help > "$tmp/new-help" ||
       ! grep -Fq '[--template firefly|windpost|minimal|blank|studio]' "$tmp/new-help" ||
       ! timeout 15 env -i PATH= "$pkg/framewake" assets --help > "$tmp/asset-help" ||
       grep -Eiq 'skyhook|glb' "$tmp/new-help" "$tmp/asset-help" "$pkg/README.md"; then
        echo "Expected the 2D generator and guide" >&2
        exit 1
    fi
    reject_experiment() {
        if timeout 15 env -i PATH= "$pkg/framewake" "$@" > "$tmp/out" 2> "$tmp/error"; then
            echo "The 2D generator accepted an experimental command" >&2
            exit 1
        else
            [[ $? == 1 && ! -s "$tmp/out" && -s "$tmp/error" ]]
        fi
    }
    reject_experiment new "$tmp/fresh lift" --template skyhook
    reject_experiment assets glb --help
    reject_experiment assets glb build "$pkg/fall.fwmr" "$tmp/out.pack"
    [[ ! -e "$tmp/fresh lift" && ! -L "$tmp/fresh lift" && ! -e "$tmp/out.pack" && ! -L "$tmp/out.pack" ]]
else
    if ! timeout 15 env -i PATH= "$pkg/skyhook" --shift-lift 261 5 266 > "$tmp/lift.txt" ||
       ! grep -Fxq 'Original (grace=3) fell at 304.' "$tmp/lift.txt" ||
       ! grep -Fxq 'Trial (grace=3) docked at 351.' "$tmp/lift.txt" ||
       ! grep -Fxq 'Trial left platform 11 on input 262.' "$tmp/lift.txt" ||
       ! grep -Fxq 'Discarded trial. Original is paused at 266.' "$tmp/lift.txt"; then
        echo "Skyhook did not reproduce the lift trial" >&2
        exit 1
    fi
fi
(cd "$pkg" && timeout 15 ./motion --record "$tmp/fall.fwmr")
if ! cmp "$tmp/fall.fwmr" "$pkg/fall.fwmr"; then
    echo "Motion recording differs from the original fall" >&2
    exit 1
fi
# The CLI checks use assertions, even when the caller sets PYTHONOPTIMIZE.
timeout 60 python3 -E -B example/terrain_test.py "$pkg/motion"

# Rebuild with the packaged modules. Check startup scripts, styles and notices too.
# The ledge checks also build the native example from this revision.
bash release/source.sh "${profile[@]}" "$commit" "$tmp/site"
mkdir "$tmp/site/target"
node --input-type=module - "$out" "$pkg" "$tmp/site/target" <<'JS'
import assert from "node:assert/strict"
import {spawn, spawnSync} from "node:child_process"
import {once} from "node:events"
import {Script} from "node:vm"
import {readFileSync, writeFileSync} from "node:fs"
import {createEngine} from "./studio/engine.mjs"
import {createGame} from "./tidewatch-web/engine.mjs"
import {createGame as createFirefly} from "./starter/web/engine.mjs"
import {openEvidence} from "./starter/web/evidence.mjs"
import {createWorkshop} from "./windpost/web/engine.mjs"

const [out, pkg, target] = process.argv.slice(2)
const harbour = JSON.parse(readFileSync(pkg + "/harbour.json"))
const fall = JSON.parse(readFileSync(pkg + "/fall.json"))
// The unused buttons after the fall must survive the rule edit too.
assert.deepEqual(fall, {...harbour, rules: {...harbour.rules, grace: 0}})

const eventOptions = {
    cwd: pkg, timeout: 15000, killSignal: "SIGKILL",
    env: {...process.env, SDL_VIDEODRIVER: "dummy", SDL_AUDIODRIVER: "dummy"}
}
function query(tool, args, status = 0, diagnostic) {
    const result = spawnSync("./" + tool, args, {...eventOptions, encoding: "utf8"})
    assert.equal(result.status, status, result.stderr)
    if (status === 0) {
        assert.equal(result.stderr, "")
        return JSON.parse(result.stdout)
    }
    assert.equal(result.stdout, "")
    assert.match(result.stderr, diagnostic)
}

const hit = query("firefly", ["--explain", "glide.json", "143"])
assert.deepEqual([hit.result, hit.tick, hit.boundary, hit.status], ["ready", 143, 144, "lost"])
assert.deepEqual(hit.events.map(e => e.kind), ["contact", "loss"])
const thorn = hit.events[0].target
assert.deepEqual([thorn.actor.kind, thorn.actor.position.x, thorn.motion.x], ["thorn", 74, -2])
assert.deepEqual(query("firefly", ["--previous", "glide.json", "144", "thorn"]), hit)
const pickup = query("firefly", ["--next", "glide.json", "0", "pickup"])
assert.deepEqual([pickup.tick, pickup.boundary, pickup.score], [54, 55, 1])
assert.deepEqual(pickup.events.map(e => e.kind), ["contact", "pickup"])
assert.deepEqual(query("firefly", ["--previous", "glide.json", "143", "any"]), pickup)
assert.deepEqual(query("firefly", ["--next", "glide.json", "143", "any"]), hit)
const win = query("firefly", ["--next", "climb.json", "0", "win"])
assert.deepEqual([win.tick, win.boundary, win.status, win.score], [1199, 1200, "won", 12])
assert.deepEqual(query("firefly", ["--explain", "glide.json", "144"]), {result: "missing"})
assert.deepEqual(query("firefly", ["--next", "glide.json", "0", "win"]), {result: "missing"})
query("firefly", ["--next", "glide.json", "145", "any"], 1, /^boundary must be in 0\.\.144/)
query("firefly", ["--next", "glide.json", "0", "unknown"], 1, /^expected any, contact/)
query("firefly-player", ["--break", "unknown", "--record"], 2, /^usage: play /)
query("firefly-player", ["--break", "any", "--png"], 2, /^usage: play /)

const turn = query("logbook", ["explain", "gull-haven.json", "1"])
assert.deepEqual(turn, {
    version: 1, district: 0, turn: 1, order: "N", pursuit: true, lanterns: 1, state: "playing",
    before: {x: 3, y: 8}, requested: {x: 0, y: -1}, applied: {x: 0, y: -1}, after: {x: 3, y: 7},
    events: [
        {Pickup: {at: {x: 3, y: 7}, lanterns: 1}},
        {Patrol: {index: 0, before: {x: 2, y: 1}, applied: {x: 0, y: 1}, after: {x: 2, y: 2}, capture: "none"}}
    ]
})
query("logbook", ["explain", "gull-haven.json", "22"], 1, /^logbook: missing order at turn 22/)

// Even an early query must reject an input after the terminal state.
for (const [file, field, tool, mode] of [["glide", "inputs", "firefly", "--explain"],
                                         ["gull-haven", "orders", "logbook", "explain"]]) {
    const recording = JSON.parse(readFileSync(pkg + "/" + file + ".json"))
    recording[field] += "."
    const invalid = target + "/" + file + ".json"
    writeFileSync(invalid, JSON.stringify(recording), {flag: "wx"})
    const diagnostic = tool === "firefly" ? /^invalid flight in / : /^logbook: invalid voyage in /
    query(tool, [mode, invalid, "1"], 1, diagnostic)
}

// Give a live player time to advance past the pickup if it only printed
// the event. SDL turns SIGTERM into a quit event. A replay must also
// preserve all the inputs after the stop.
const straight = JSON.parse(readFileSync(pkg + "/glide.json"))
// The cursor must reach the loss when the filter never matches.
const end = spawnSync("./firefly-player", ["--replay", "glide.json", "--break", "win"],
                      {...eventOptions, encoding: "utf8"})
assert.equal(end.status, 0, end.stderr)
assert.equal(end.stderr, "")
assert.equal(end.stdout, "tick 144 | Status.Lost | score 1/12\n")
for (const args of [[], ["--replay", "glide.json"]]) {
    const player = spawn("./firefly-player", [...args, "--break", "any", "--boxes", "--record"], eventOptions)
    let recording = "", stop = "", quit, sent = false
    player.stdout.on("data", chunk => recording += chunk)
    player.stderr.on("data", chunk => {
        stop += chunk
        if (!quit && stop.includes("\n")) {
            // The last 89 ticks of the replay take under 1.5 seconds of game time.
            quit = setTimeout(() => { sent = player.kill("SIGTERM") }, args.length ? 2000 : 250)
        }
    })
    const [status] = await once(player, "close")
    clearTimeout(quit)
    assert.equal(status, 0, stop)
    assert(sent, "Player exited before quit at pickup")
    assert.deepEqual(JSON.parse(stop), pickup)
    const inputs = args.length ? straight.inputs : straight.inputs.slice(0, pickup.boundary)
    assert.deepEqual(JSON.parse(recording), {...straight, inputs})
}

// Each of these terminal effects plays alone. Compare both channels to
// the entire browser clip, including its tail after the last input.
function checkAudio(tool, file, tick, clip, tailTicks = 0, flags = []) {
    const mode = tool === "firefly" ? "--audio" : "audio"
    const result = spawnSync("./" + tool, [...flags, mode, file], {cwd: pkg, timeout: 15000})
    assert.equal(result.status, 0, result.stderr?.toString())
    const wav = result.stdout
    const start = tick * 800
    const frames = Math.max((tick + 1 + tailTicks) * 800, start + clip.length)
    assert.equal(wav.length, 44 + 4 * frames)
    assert.equal(wav.toString("ascii", 0, 4), "RIFF")
    assert.equal(wav.readUInt32LE(4), wav.length - 8)
    assert.equal(wav.toString("ascii", 8, 16), "WAVEfmt ")
    assert.equal(wav.readUInt16LE(20), 1)
    assert.equal(wav.readUInt16LE(22), 2)
    assert.equal(wav.readUInt32LE(24), 48000)
    assert.equal(wav.readUInt16LE(34), 16)
    assert.equal(wav.toString("ascii", 36, 40), "data")
    assert.equal(wav.readUInt32LE(40), 4 * frames)
    assert(clip.some(Boolean))
    for (let i = start; i < frames; i++) {
        const expected = (clip[i - start] ?? 0) * 32768
        assert.equal(wav.readInt16LE(44 + 4*i), expected, file + " left frame " + i)
        assert.equal(wav.readInt16LE(46 + 4*i), expected, file + " right frame " + i)
    }
}

function checkExplanations(tool, file, explain, walk, jump, end, outcome, repaired) {
    function native(tick) {
        return spawnSync("./" + tool, ["explain", file, String(tick)],
                         {cwd: pkg, encoding: "utf8", timeout: 15000})
    }
    function report(tick) {
        const result = native(tick)
        assert.equal(result.status, 0, result.stderr)
        const step = explain(tick)
        assert.deepEqual(step, JSON.parse(result.stdout), file + " tick " + tick)
        return step
    }
    assert.equal(report(walk).walked_off, true)
    const step = report(jump)
    assert.deepEqual([step.support, step.jump], repaired ? ["grace", "press"] : ["unsupported", "none"])
    assert.equal(report(end - 1).outcome, outcome)
    const unused = native(end)
    assert.equal(unused.status, 1)
    assert.equal(unused.stdout, "")
    assert.ok(unused.stderr.startsWith(tool + ":"))
    assert.throws(() => explain(end), RangeError)
}

for (const name of ["crossing", "framewake", "tidewatch", "firefly", "windpost", "mote", "ledges", "motion"]) {
    const html = readFileSync(out + "/" + name + ".html", "utf8")
    assert(html.includes("Blood 0.0.25"))
    const data = id => Buffer.from(html.match(new RegExp('id="' + id + '">([^<]+)</script>'))[1], "base64")
    const wasm = data(name === "framewake" || name === "windpost" ? "wasm" : "module")
    assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(wasm)), [])
    if (name === "windpost") {
        const game = await createWorkshop(wasm)
        const original = readFileSync(pkg + "/original.fwtm")
        const demo = readFileSync(pkg + "/demo.keys")
        assert.deepEqual(Buffer.from(game.map(0)), original)
        assert.deepEqual(Buffer.from(game.keys(0)), demo.subarray(0, -1))
        assert(game.stroke(Uint8Array.of(9, 10, 1)))
        assert.deepEqual(Buffer.from(game.map(1)), readFileSync(pkg + "/repaired.fwtm"))
        const end = game.state(1, 583)
        assert.deepEqual([end.status, end.collected, end.first, end.through, end.different], [1, 63, 47, 60, 14])
        assert(game.undo())
        assert.deepEqual(Buffer.from(game.map(1)), original)
        assert.deepEqual(Buffer.from(game.map(0)), original)
        const route = readFileSync(pkg + "/original.fwpr")
        const grace = readFileSync(pkg + "/grace.fwpr")
        assert(game.openRoute(route) && game.loadRoute(grace))
        assert.deepEqual(Buffer.from(game.route(0)), route)
        assert.deepEqual(Buffer.from(game.route(1)), grace)
        assert.equal(game.rules(0).grace, 3)
        assert.deepEqual(game.rules(1), {...game.rules(0), grace: 5})
        assert.equal(game.state(1, 583).collected, 63)
        checkAudio("post", "original.fwpr", 59, game.sound(2))
        const defaults = spawnSync("./post", ["pack"], eventOptions)
        assert.equal(defaults.status, 0, defaults.stderr?.toString())
        assert.deepEqual(Buffer.from(game.assets()), defaults.stdout)
        const dusk = readFileSync(pkg + "/dusk.wpap")
        assert(game.loadAssets(dusk))
        assert(!game.loadAssets(readFileSync(pkg + "/default.twap")))
        assert.deepEqual(Buffer.from(game.assets()), dusk)
        assert.deepEqual(Buffer.from(game.route(0)), route)
        assert.deepEqual(Buffer.from(game.route(1)), grace)
        checkAudio("post", "original.fwpr", 59, game.sound(2), 0, ["--assets", "dusk.wpap"])
        checkExplanations("post", "original.fwpr", tick => game.explain(0, tick),
                          46, 51, 60, "Status.Fell", false)
        checkExplanations("post", "grace.fwpr", tick => game.explain(1, tick),
                          46, 51, 583, "Status.Delivered", true)
        writeFileSync(target + "/windpost.wasm", wasm, {flag: "wx"})
        continue
    }
    if (name !== "crossing") {
        const module = name === "framewake" ? "studio" : name
        writeFileSync(target + "/" + module + ".wasm", wasm, {flag: "wx"})
    }
    if (name === "motion") {
        new Script(html.match(/id="worker">([\s\S]+?)<\/script>/)[1])
        writeFileSync(target + "/fall.fwmr", data("sample"), {flag: "wx"})
        continue
    }
    // These modules are tested below against their native programs.
    if (name === "mote" || name === "ledges") continue
    if (name === "tidewatch") {
        const game = await createGame(wasm)
        assert.deepEqual(Buffer.from(game.pack()), readFileSync(pkg + "/default.twap"))
        const voyage = readFileSync(pkg + "/gull-haven.json")
        assert.deepEqual(game.explain(voyage, 1), turn)
        assert.throws(() => game.explain(voyage, 22), /Missing order/)
        const invalid = readFileSync(target + "/gull-haven.json")
        assert.throws(() => game.explain(invalid, 1), /Invalid Tidewatch voyage/)
    } else if (name === "firefly") {
        const {summary} = await openEvidence(wasm, readFileSync(out + "/firefly-assist.json"))
        assert.equal(summary.inputs, straight.inputs)
        assert.equal(summary.fork, 137)
        assert.deepEqual(summary.baseline, {end: 144, score: 1, status: "lost"})
        assert.deepEqual(summary.candidate, {end: 144, score: 1, status: "playing"})
        assert.deepEqual(summary.boundaries, [138, 139, 140, 141, 142, 143, 144])

        const game = await createFirefly(wasm)
        const climb = JSON.parse(readFileSync(pkg + "/climb.json"))
        const glide = readFileSync(pkg + "/glide.json")
        const saved = () => JSON.parse(Buffer.from(game.save()))
        assert(game.demo())
        assert.deepEqual(saved(), climb)
        assert.equal(game.state().status, "won")
        assert(game.open(glide))
        assert.deepEqual(game.state(), {tick: 144, end: 144, score: 1, status: "lost", spare: false, x: 64, y: 104})
        assert.deepEqual(game.nextEvent(0, "pickup"), pickup)
        assert.deepEqual(game.previousEvent(144, "thorn"), hit)
        assert(game.seek(0))
        for (const stop of [pickup, hit]) {
            for (let tick = game.state().tick; tick < stop.tick; tick++)
                assert.equal(game.replayWatching("any"), "advanced")
            assert.equal(game.replayWatching("any"), "hit")
            assert.equal(game.state().tick, stop.boundary)
            assert.deepEqual(game.explain(stop.tick), stop)
            assert.deepEqual(saved(), straight)
        }
        assert.equal(game.replayWatching("any"), "end")
        checkAudio("firefly", "glide.json", 143, game.sound(1))

        // Take the demo's first upward step. An input after the loss must
        // be rejected without replacing either flight.
        assert(game.seek(90) && game.step(true))
        const branch = game.state()
        const trial = {firefly: 1, inputs: climb.inputs.slice(0, 91)}
        assert.equal(branch.tick, 91)
        assert(branch.spare)
        assert.deepEqual(saved(), trial)
        const invalid = readFileSync(target + "/glide.json")
        assert.throws(() => game.open(invalid), /Invalid Firefly flight/)
        assert.deepEqual(game.state(), branch)
        assert.deepEqual(saved(), trial)
        assert(game.swap())
        assert.equal(game.state().tick, 90)
        assert.deepEqual(saved(), JSON.parse(glide))
    } else {
        const engine = await createEngine(wasm)
        assert.deepEqual(engine.demo(), harbour)
        if (name === "crossing") assert.deepEqual(JSON.parse(data("recording")), harbour)
        if (name === "framewake") {
            const {project, left, right, report} = engine.prepareProject(readFileSync(pkg + "/jump.fw.json"))
            assert.deepEqual(project.original, fall)
            assert.deepEqual(project.trial, harbour)
            assert.deepEqual([project.view, project.boundary, left.end, right.end], ["trial", 38, 39, 341])
            for (const [command, expected] of [["compare", report.world], ["compare-all", report.samples]]) {
                const result = spawnSync("./wake", [command, "fall.json", "harbour.json"],
                                         {cwd: pkg, encoding: "utf8", timeout: 15000})
                assert.equal(result.status, 0, result.stderr)
                assert.deepEqual(JSON.parse(result.stdout), expected, command)
            }
        }
        const missed = engine.run(fall), rescued = engine.run(harbour)
        checkAudio("wake", "fall.json", 38, engine.sound(2), 30)
        checkExplanations("wake", "fall.json", tick => engine.explain(missed, tick),
                          27, 29, 39, "Outcome.Fell", false)
        checkExplanations("wake", "harbour.json", tick => engine.explain(rescued, tick),
                          27, 29, 341, "Outcome.Arrived", true)
    }
}
JS
(
    cd "$tmp/site"
    unset BLOOD_CPU
    export BLOOD_OFFLINE=1 XDG_CACHE_HOME="$tmp/site-cache" BLOOD_WASM_LD="$(command -v wasm-ld)"
    blood run webexport.main -- studio
    blood run webexport.main -- tidewatch
    blood run webexport.main -- firefly
    blood run webexport.main -- windpost
    node minimal/web/test.mjs
    blood run webexport.main -- mote
    blood run webexport.main -- ledges
    if ! cmp target/fall.fwmr "$pkg/fall.fwmr"; then
        echo "Motion page sample differs from the packaged fall" >&2
        exit 1
    fi
    blood run webexport.main -- motion target/fall.fwmr
    for page in framewake.html crossing.html tidewatch.html firefly.html windpost.html mote.html ledges.html motion.html; do
        if ! cmp "target/$page" "$out/$page"; then
            echo "Bundled page differs from the source build: $page" >&2
            exit 1
        fi
    done
    timeout 90 node tools/studio_test.mjs "$pkg/wake"
    timeout 90 node tools/suite_test.mjs "$pkg/wake"
    blood build flight.ledges.main --release -o target/ledges
    node ledges/web/test.mjs
    timeout 90 node ledges/web/recording_test.mjs "$pkg/motion"
    BLOOD_WASM_LD="$(command -v wasm-ld)" blood build ledgeweb \
        --target wasm32-unknown-unknown --emit cdylib --release -o target/rebuilt-ledges.wasm
    cmp target/ledges.wasm target/rebuilt-ledges.wasm
    BLOOD_WASM_LD="$(command -v wasm-ld)" blood build motionweb \
        --target wasm32-unknown-unknown --emit cdylib --release -o target/rebuilt-motion.wasm
    cmp target/motion.wasm target/rebuilt-motion.wasm
    timeout 90 node motion/web/engine_test.mjs "$pkg/motion"
)

tools/smoke.sh "$pkg/wake"
logbook/smoke.sh "$pkg/logbook"
python3 -IB scaffold/test_assets.py "$pkg/framewake" "$pkg/post" "$pkg/logbook"
cmp docs/firefly-boxes.png "$pkg/thorn.png"
env -i PATH= "$pkg/framewake" new "$tmp/fresh project"
env -i PATH= "$pkg/framewake" new "$tmp/fresh route" --template windpost
env -i PATH= "$pkg/framewake" new "$tmp/fresh pond" --template minimal
env -i PATH= "$pkg/framewake" new "$tmp/fresh blank" --template blank
env -i PATH= "$pkg/framewake" new "$tmp/fresh studio" --template studio
lift=()
if (( ! ${#profile[@]} )); then
    python3 -EB experiments/assets3d/test_importer.py --framewake "$pkg/framewake"
    lift=("$tmp/fresh lift")
    env -i PATH= "$pkg/framewake" new "${lift[0]}" --template skyhook
fi
if "$pkg/framewake" new "$tmp/fresh project" --template windpost 2>"$tmp/error"; then exit 1; fi
grep -q 'already exists' "$tmp/error"
python3 - "$tmp/fresh project" "$tmp/fresh route" "$tmp/fresh pond" "$tmp/fresh blank" "$tmp/fresh studio" "${lift[@]}" <<'PY'
from pathlib import Path
import sys


def inventory(manifest):
    return {dest: Path(src).read_bytes()
            for src, dest in (line.split() for line in Path(manifest).read_text().splitlines())}


firefly = inventory("scaffold/files.txt")
vendor = {path: data for path, data in firefly.items()
          if path.startswith(("vendor/engine/", "vendor/desktop/", "vendor/draw/", "vendor/sound/"))}
windpost = vendor | inventory("scaffold/windpost.txt")
minimal = vendor | inventory("scaffold/minimal.txt")
blank = {path: data for path, data in vendor.items() if path.startswith(("vendor/engine/", "vendor/draw/"))}
projects = [firefly, windpost, minimal, blank | inventory("scaffold/blank.txt"),
            vendor | inventory("scaffold/studio.txt")]
if len(sys.argv) == 7:
    engine = {path: data for path, data in vendor.items() if path.startswith("vendor/engine/")}
    projects.append(engine | inventory("scaffold/skyhook.txt"))
for root, expected in zip(sys.argv[1:], projects, strict=True):
    project = Path(root)
    actual = {path.relative_to(project).as_posix(): path.read_bytes()
              for path in project.rglob("*") if path.is_file()}
    if actual != expected:
        raise SystemExit(f"Generated project differs from the source inventory at {project}")
PY
if (( ! ${#profile[@]} )); then
    (
        cd "$tmp/fresh lift"
        export BLOOD_OFFLINE=1 XDG_CACHE_HOME="$tmp/lift-cache"
        unset BLOOD_CPU
        blood test skyhook --engine native --release
        blood build skyhookcli.main --release -o "$tmp/skyhook"
        compare_lift() {
            timeout 15 "$pkg/skyhook" "$@" > "$tmp/packaged-lift"
            timeout 15 "$tmp/skyhook" "$@" | cmp "$tmp/packaged-lift" -
        }
        compare_lift
        compare_lift 265 4 347
        compare_lift --shift-lift 261 5 266
        compare_lift --shift-lift 261 3 262
        compare_lift --shift-lift 0 -190 304
        compare_lift --shift-lift 260 4 351
        for tool in "$pkg/skyhook" "$tmp/skyhook"; do
            if timeout 15 "$tool" --shift-lift 262 5 266 > "$tmp/out" 2> "$tmp/err"; then
                echo "Skyhook accepted a lift overlapping the rider" >&2
                exit 1
            else
                [[ $? == 1 && ! -s "$tmp/out" ]]
                grep -q '^Usage: skyhook' "$tmp/err"
            fi
        done
    )
fi
(
    cp -R "$tmp/fresh pond" "$tmp/far pond"
    export BLOOD_OFFLINE=1 XDG_CACHE_HOME="$tmp/pond-cache"
    unset BLOOD_CPU
    # Check the supplied file before using its final controls in an edit.
    # Different inputs can produce identical positions after the replay wins.
    cd "$tmp/far pond"
    sed -i 's/x: 280, y: 48/x: 284, y: 48/; s/DEMO_TICKS: u64 = 124/DEMO_TICKS: u64 = 126/' game/game.blood
    blood build demo.main --release -o "$tmp/far-demo"
    timeout 15 "$tmp/far-demo" --record > "$tmp/far-lantern.mote"
    if ! cmp "$tmp/far-lantern.mote" "$out/far-lantern.mote"; then
        echo "Mote recording differs from the far lantern demo" >&2
        exit 1
    fi

    cd "$tmp/fresh pond"
    mkdir target
    BLOOD_WASM_LD="$(command -v wasm-ld)" blood build moteweb \
        --target wasm32-unknown-unknown --emit cdylib --release -o target/mote.wasm
    cmp target/mote.wasm "$tmp/site/target/mote.wasm"
    blood run webexport.main -- mote
    cmp target/mote.html "$out/mote.html"
    TMPDIR="$tmp" node web/parity.mjs "$out/far-lantern.mote"
    blood build demo.main --release -o "$tmp/demo"
    blood build moteplay.main --release -o "$tmp/moteplay"
    timeout 15 "$tmp/demo" | grep -Fx 'All lamps lit at tick 124. Replay from tick 120 matched the final state.'
    timeout 15 "$tmp/demo" --record > "$tmp/pond.mote"
    timeout 15 "$tmp/demo" --retry "$out/far-lantern.mote" 123 right | cmp "$tmp/pond.mote" -
    # Move just the third centre. Its preview must match the independent
    # far-pond build byte for byte, including both inputs beyond this win.
    timeout 15 "$tmp/demo" --replay "$out/far-lantern.mote" | cmp "$tmp/pond.mote" -
    timeout 15 "$tmp/demo" --move-lamp "$out/far-lantern.mote" 2 284 48 | cmp "$out/far-lantern.mote" -
    timeout 15 "$tmp/far-demo" --move-lamp "$out/far-lantern.mote" 2 280 48 | cmp "$tmp/pond.mote" -
    # Turning before today's win keeps both remaining controls from the download.
    timeout 15 "$tmp/demo" --replace "$out/far-lantern.mote" 123 up > "$tmp/turn.mote"
    timeout 15 "$tmp/demo" --retry "$out/far-lantern.mote" 123 up right right | cmp "$tmp/turn.mote" -
    if timeout 15 "$tmp/demo" --replace "$out/far-lantern.mote" 124 up > "$tmp/rejected.mote" 2> "$tmp/error"; then
        exit 1
    fi
    test ! -s "$tmp/rejected.mote"
    grep -q 'input 124 is unreachable because replay ended at boundary 124' "$tmp/error"
    # The demo also wins at 124 from a fresh start. Give SDL a distinct
    # prefix and a final input that it must replace at boundary 123.
    timeout 15 "$tmp/demo" --retry "$tmp/pond.mote" 120 up-right right down-right up-right > "$tmp/detour.mote"
    timeout 15 "$tmp/demo" --retry "$tmp/detour.mote" 123 right > "$tmp/return.mote"
    if cmp -s "$tmp/pond.mote" "$tmp/return.mote" || cmp -s "$tmp/detour.mote" "$tmp/return.mote"; then
        echo "Expected the retry to differ from both the demo and the detour" >&2
        exit 1
    fi
    # Follow the guide and search again from each reunion.
    timeout 15 "$tmp/demo" --retry "$tmp/pond.mote" 0 up right up right > "$tmp/high.mote"
    timeout 15 "$tmp/demo" --retry "$tmp/pond.mote" 0 right up right up > "$tmp/low.mote"
    node --input-type=module - "$tmp/demo" "$out/far-lantern.mote" "$tmp/pond.mote" \
        "$tmp/high.mote" "$tmp/low.mote" "$tmp/turn.mote" <<'JS'
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"

const [, , demo, file, pond, high, low, turn] = process.argv
function read(...args) {
    return JSON.parse(execFileSync(demo, args, {timeout: 15000}))
}
const current = {
    speed: 2, threshold_squared: 64, inset: 8,
    lamps: [{x: 80, y: 76}, {x: 176, y: 136}, {x: 280, y: 48}],
}
const far = {...current, lamps: [...current.lamps.slice(0, 2), {x: 284, y: 48}]}
assert.deepEqual(read("--rules", file), {recorded: far, current, equal: false})
function previewCheck(boundary) {
    return read("--explain-lamp", file, "2", "284", "48", String(boundary))
}
function thirdLamp(centre, x, distance, lit) {
    return {centre: {x: centre, y: 48}, position: {x, y: 48}, distance_squared: distance,
        threshold_squared: 64, lit_before: false, lit_this_step: lit}
}
assert.deepEqual(previewCheck(0), {boundary: 0, id: 2, left: null, right: null})
assert.deepEqual(previewCheck(124), {
    boundary: 124, id: 2, left: thirdLamp(280, 272, 64, true), right: thirdLamp(284, 272, 144, false),
})
assert.deepEqual(previewCheck(126), {
    boundary: 126, id: 2, left: null, right: thirdLamp(284, 276, 64, true),
})
for (const name of [pond, turn]) {
    assert.deepEqual(read("--rules", name), {recorded: current, current, equal: true})
}
for (const from of [0, 2, 4]) {
    const gap = from === 4 ? null : {first: from + 1, last: from + 1, rejoin: from + 2}
    assert.deepEqual(read("--next-gap", high, low, String(from)), {
        from, common_through: 4, position: gap, state: gap,
    })
}
const replay = {tick: 124, x: 272, y: 48, lit: 7, won: true}
// A stored comparison must work in both directions. Replaying either
// input stream here would light the last lantern at the same boundary.
const farState = {tick: 124, x: 272, y: 48, lit: 3}
const pondState = {...farState, lit: 7}
const start = {state: {tick: 0, x: 24, y: 132, lit: 0}, input: null}
const buttons = {left: false, right: true, up: false, down: false}
const beyond = {state: {tick: 125, x: 274, y: 48, lit: 3}, input: buttons}
assert.equal(read("--diff", pond, turn).equal, false)
assert.deepEqual(read("--diff", file, turn), {
    equal: false, left_end: 126, right_end: 126, common_through: 126,
    shared_boundaries: 127, unmatched_left: 0, unmatched_right: 0,
    state: {first: 124, field: "x", last: 126, count: 3,
        left: farState, right: {tick: 124, x: 270, y: 46, lit: 3}},
    input: {first: 124, last: 124, count: 1,
        left: buttons, right: {...buttons, right: false, up: true}},
})
for (const [tick, x, lit] of [[125, 272, 3], [126, 274, 7]]) {
    assert.deepEqual(read("--diff-at", file, turn, String(tick)).right, {
        state: {tick, x, y: 46, lit}, input: buttons,
    })
}
for (const [a, b, left, right, extraA, extraB] of [
    [file, pond, farState, pondState, 2, 0],
    [pond, file, pondState, farState, 0, 2],
]) {
    assert.deepEqual(read("--diff", a, b), {
        equal: false, left_end: 124 + extraA, right_end: 124 + extraB,
        common_through: 124, shared_boundaries: 125,
        unmatched_left: extraA, unmatched_right: extraB,
        state: {first: 124, field: "lit", last: 124, count: 1, left, right},
        input: {first: null, last: null, count: 0, left: null, right: null},
    })
    assert.deepEqual(read("--diff-at", a, b, "0"), {
        boundary: 0, input_equal: null, state_equal: true, left: start, right: start,
    })
    assert.deepEqual(read("--diff-at", a, b, "124"), {
        boundary: 124, input_equal: true, state_equal: false,
        left: {state: left, input: buttons}, right: {state: right, input: buttons},
    })
    assert.deepEqual(read("--next-gap", a, b, "0"), {
        from: 0, common_through: 124, position: null, state: {first: 124, last: 124, rejoin: null},
    })
    assert.deepEqual(read("--diff-at", a, b, "125"), {
        boundary: 125, input_equal: null, state_equal: null,
        left: extraA ? beyond : null, right: extraB ? beyond : null,
    })
}
assert.deepEqual(read("--compare", file), {
    equal: false, original_end: 126, replay_end: 124,
    original: {tick: 126, x: 276, y: 48, lit: 7, won: true}, replay,
    compared_from: 0, compared_through: 124, unmatched_original: 2, unmatched_replay: 0,
    first: 124, field: "lit", last: 124, count: 1,
})
const at = read("--inspect", file, "124")
assert.equal(at.boundary, 124)
assert.deepEqual(at.original, {...replay, lit: 3, won: false})
assert.deepEqual(at.replay, replay)
const first = read("--explain", file, "0")
assert.equal(first.input, null)
assert.equal(first.step, null)
const hit = read("--explain", file, "124")
assert.deepEqual(hit.original_before, {tick: 123, x: 270, y: 48, lit: 3})
assert.deepEqual(hit.original, {tick: 124, x: 272, y: 48, lit: 3})
assert.deepEqual(hit.input, {left: false, right: true, up: false, down: false})
assert.deepEqual(hit.replay_before, {...hit.original_before, won: false})
assert.deepEqual(hit.replay, replay)
assert.deepEqual(hit.step.lamps[2], {id: 2, centre: {x: 280, y: 48},
    distance_squared: 64, threshold_squared: 64, lit_this_step: true})
const past = read("--explain", file, "125")
assert.deepEqual(past.original_before, hit.original)
assert.deepEqual(past.input, hit.input)
assert.deepEqual(past.replay_before, replay)
assert.deepEqual(past.original, {tick: 125, x: 274, y: 48, lit: 3})
assert.equal(past.replay, null)
assert.equal(past.step, null)
JS

    timeout 15 "$tmp/far-demo" --explain "$tmp/pond.mote" 124 > "$tmp/miss.json"
    node --input-type=module - "$tmp/miss.json" <<'JS'
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"

const miss = JSON.parse(readFileSync(process.argv[2], "utf8"))
assert.deepEqual(miss.original, {tick: 124, x: 272, y: 48, lit: 7})
assert.deepEqual(miss.replay, {tick: 124, x: 272, y: 48, lit: 3, won: false})
assert.deepEqual(miss.step.lamps[2], {id: 2, centre: {x: 284, y: 48},
    distance_squared: 144, threshold_squared: 64, lit_this_step: false})
JS
)
(
    cd "$tmp/fresh project"
    export BLOOD_OFFLINE=1 XDG_CACHE_HOME="$tmp/cache"
    mkdir target
    # A possible replay alone cannot establish which rule produced it.
    python3 retry.py --save "$tmp/firefly-assist.json" assist.blood.example
    if ! cmp "$tmp/firefly-assist.json" "$out/firefly-assist.json"; then
        echo "Firefly evidence differs from the native assist example" >&2
        exit 1
    fi
    blood run retry.blood -- --save "$tmp/native-assist.json" assist.blood.example > "$tmp/trial-report"
    cmp "$tmp/native-assist.json" "$out/firefly-assist.json"
    # Run the shipped launcher in a generated project. Check both labels,
    # order and the two reports against the independent portable launcher.
    python3 retry.py game/rule.blood assist.blood.example > "$tmp/portable-trials"
    blood run retry.blood -- game/rule.blood assist.blood.example > "$tmp/native-trials"
    cmp "$tmp/native-trials" "$tmp/portable-trials"
    # Rebuild from the generator's own Blood sources as well. Reusing the
    # download's module here would let a stale but playable game pass.
    unset BLOOD_CPU
    BLOOD_WASM_LD="$(command -v wasm-ld)" blood build firefly_web \
        --target wasm32-unknown-unknown --emit cdylib --release -o target/firefly.wasm
    cmp target/firefly.wasm "$tmp/site/target/firefly.wasm"
    blood run webexport.main -- firefly
    cmp target/firefly.html "$out/firefly.html"
    blood build headless.main --release -o "$tmp/headless"
    blood build play.main --release -o "$tmp/play"
    "$tmp/headless" --demo | cmp "$pkg/climb.json" -
    "$tmp/headless" --show "$out/firefly-assist.json" > "$tmp/shown"
    cmp "$tmp/shown" "$tmp/trial-report"
    env -i PATH= "$pkg/firefly" --show "$out/firefly-assist.json" | cmp "$tmp/shown" -
    "$tmp/play" --resume "$pkg/glide.json" 143 --boxes --png | cmp "$pkg/thorn.png" -
)
python3 -IB release/test_record_retry.py "$pkg/firefly"
python3 -IB release/test_show.py "$pkg/firefly" "$out/firefly-assist.json"
(
    cd "$tmp/fresh route"
    export BLOOD_OFFLINE=1 XDG_CACHE_HOME="$tmp/cache"
    mkdir target
    unset BLOOD_CPU
    BLOOD_WASM_LD="$(command -v wasm-ld)" blood build postweb \
        --target wasm32-unknown-unknown --emit cdylib --release -o target/windpost.wasm
    cmp target/windpost.wasm "$tmp/site/target/windpost.wasm"
    blood run webexport.main -- windpost
    cmp target/windpost.html "$out/windpost.html"
    blood build post.main --release -o target/post
    blood build postplay.main --release -o target/windpost-player
    target/post generate 42 | cmp "$pkg/original.fwtm" -
    target/post demo | cmp "$pkg/demo.keys" -
    target/post pack | cmp <("$pkg/post" pack) -
    target/post pack dusk | cmp "$pkg/dusk.wpap" -
    blood run webexport.main -- windpost "$tmp/dusk.html" "$pkg/dusk.wpap"
    target/post frame "$pkg/repaired.fwtm" 58 "$pkg/demo.keys" | cmp "$pkg/jump.png" -
    target/windpost-player --demo --at 52 --boxes --png > "$tmp/airborne.png"
    "$pkg/windpost-player" --demo --at 52 --boxes --png | cmp "$tmp/airborne.png" -
)
docs="$PWD/docs"
cd "$pkg"
./firefly --demo | cmp climb.json -
./firefly --inspect glide.json | grep -Fx 'tick 144, Status.Lost, score 1/12, firefly at (64, 104)'
./firefly --inspect climb.json | grep -Fx 'tick 1200, Status.Won, score 12/12, firefly at (64, 124)'
./firefly --compare glide.json climb.json | grep -Fx 'First difference at tick 91. Slot 0 (firefly), position.y: left 104, right 102.'
./firefly --compare-all glide.json climb.json > "$tmp/flight-comparison"
diff - "$tmp/flight-comparison" <<'EOF'
First difference at tick 91. Slot 0 (firefly), position.y: left 104, right 102.
Controls at tick 90: left neutral, right up.
Last difference at tick 144. Differing boundaries: 54.
Compared status, score and actor slots (kind, position, size) at ticks 0 through 144. Flights end at ticks 144 and 1200.
Unmatched boundaries: left 0, right 1056.
EOF
./firefly-player --resume glide.json 143 --boxes --png | cmp thorn.png -
./wake demo | cmp harbour.json -
./wake set harbour.json grace 0 | cmp fall.json -
./wake pair fall.json harbour.json 38 | cmp jump.fw.json -
./logbook demo 0 | cmp gull-haven.json -
./logbook pack | cmp default.twap -
./logbook atlas default.twap | cmp tidewatch.png -
./logbook frame gull-haven.json 2 default.twap | cmp gull-haven.png -
./logbook effect default.twap 0 | cmp paddle.wav -
./logbook set-effect default.twap 5 paddle.wav > "$tmp/trial.twap"
./logbook effect "$tmp/trial.twap" 5 | cmp paddle.wav -
./logbook set-atlas "$tmp/trial.twap" tidewatch.png | cmp "$tmp/trial.twap" -
unset DISPLAY
timeout 15 ./post --help | grep -Fx 'usage: post'
timeout 15 ./windpost-player --help | grep -F 'usage: windpost-player '
timeout 15 ./post generate 42 | cmp original.fwtm -
timeout 15 ./post paint original.fwtm 9 10 1 | cmp repaired.fwtm -
timeout 15 ./post demo | cmp demo.keys -
timeout 15 ./post pack dusk | cmp dusk.wpap -
timeout 15 ./post pack > "$tmp/day.wpap"
timeout 15 ./post atlas dusk.wpap > "$tmp/dusk.png"
timeout 15 ./post set-atlas "$tmp/day.wpap" "$tmp/dusk.png" > "$tmp/plum.wpap"
timeout 15 ./post effect dusk.wpap fall > "$tmp/dusk.wav"
timeout 15 ./post set-effect "$tmp/plum.wpap" fall "$tmp/dusk.wav" > "$tmp/trial.wpap"
timeout 15 ./post --assets "$tmp/trial.wpap" audio original.fwpr > "$tmp/fall.wav"
timeout 15 ./post --assets dusk.wpap audio original.fwpr | cmp "$tmp/fall.wav" -
timeout 15 ./post --assets "$tmp/trial.wpap" frame repaired.fwtm 58 demo.keys > "$tmp/plum.png"
timeout 15 ./post --assets dusk.wpap frame repaired.fwtm 58 demo.keys | cmp "$tmp/plum.png" -
if cmp -s jump.png "$tmp/plum.png"; then echo "Courier did not change" >&2; exit 1; fi
generated="$tmp/fresh route/target/post"
for tool in ./post "$generated"; do
    timeout 15 "$tool" route original.fwtm demo.keys | cmp original.fwpr -
    timeout 15 "$tool" tune original.fwpr grace 5 | cmp grace.fwpr -
    timeout 15 "$tool" jump original.fwpr 51 > "$tmp/missed"
    cmp "$tmp/missed" - <<'JSON'
{"tick":51,"played_ticks":60,"support":"unsupported","walked_off_tick":46,"first_unsupported_tick":50,"result":"expired","resolved_tick":55,"landing":"not_applicable","landing_boundary":null}
JSON
    timeout 15 "$tool" jump grace.fwpr 51 > "$tmp/landed"
    cmp "$tmp/landed" - <<'JSON'
{"tick":51,"played_ticks":583,"support":"grace","walked_off_tick":46,"first_unsupported_tick":null,"result":"press","resolved_tick":51,"landing":"landed","landing_boundary":69}
JSON
    timeout 15 "$tool" compare-jumps original.fwpr grace.fwpr > "$tmp/jumps"
    cmp "$tmp/jumps" - <<'JSON'
{"compared_ticks":60,"first_difference":{"tick":51,"a":"none","b":"press"},"last_difference":51,"different_ticks":1,"unmatched_a":0,"unmatched_b":523}
JSON
done
for route in original.fwpr grace.fwpr; do
    timeout 15 ./post map "$route" | cmp original.fwtm -
    timeout 15 ./post keys "$route" | cmp demo.keys -
    end=60
    if [[ $route == grace.fwpr ]]; then end=583; fi
    for tick in 46 51 "$((end - 1))"; do
        timeout 15 ./post explain "$route" "$tick" > "$tmp/report"
        timeout 15 "$generated" explain "$route" "$tick" | cmp "$tmp/report" -
    done
    if timeout 15 "$generated" explain "$route" "$end" > "$tmp/unused" 2> "$tmp/error"; then
        echo "Generated post accepted unused tick $end in $route" >&2
        exit 1
    else
        test "$?" = 1
    fi
    test ! -s "$tmp/unused"
    grep -q '^post:' "$tmp/error"
done
timeout 15 ./post frame repaired.fwtm 58 demo.keys | cmp jump.png -
cmp "$docs/windpost.png" jump.png
timeout 15 ./post input demo.keys 51 2 49 6 > "$tmp/early.keys"
check_route() {
    local first=$1 field=$2 count=$3
    shift 3
    timeout 15 ./post compare "$@" > "$tmp/comparison"
    diff - "$tmp/comparison" <<EOF
Compared boundaries 0 through 60. First difference at boundary $first: Field.$field.
Differing poses: $count. Last difference at boundary 60.
Comparison unknown for boundaries 61 through 583.
Original: Status.Fell at boundary 60, stamps 0/6
Trial: Status.Delivered at boundary 583, stamps 6/6
EOF
}
check_route 47 Grace 14 original.fwpr grace.fwpr
check_route 47 PositionY 14 original.fwtm repaired.fwtm demo.keys
check_route 50 PositionY 11 original.fwtm original.fwtm demo.keys "$tmp/early.keys"
export SDL_VIDEODRIVER=missing SDL_AUDIODRIVER=missing
# The flight loaded before the window failed. Preserve its recorded future.
status=0
timeout -k 2 15 ./firefly-player --resume glide.json 90 --break any --record \
    > "$tmp/retry.json" 2> "$tmp/error" || status=$?
test "$status" = 1
cmp glide.json "$tmp/retry.json"
grep -Fq 'Saved the active flight.' "$tmp/error"
for route in original.fwpr grace.fwpr; do
    timeout 15 ./windpost-player --route "$route" --at 52 --png > "$tmp/$route.png"
    timeout 15 "$tmp/fresh route/target/windpost-player" --route "$route" --at 52 --png | cmp "$tmp/$route.png" -
done
timeout 15 ./windpost-player --map original.fwtm --replay demo.keys --at 52 --png | cmp "$tmp/original.fwpr.png" -
if cmp -s "$tmp/original.fwpr.png" "$tmp/grace.fwpr.png"; then
    echo "Expected different poses after the jump" >&2
    exit 1
fi
timeout 15 ./windpost-player --map original.fwtm --replay demo.keys --at 47 --boxes --png | cmp "$docs/windpost-grace.png" -
timeout 15 ./windpost-player --demo --at 52 --boxes --png | cmp "$docs/windpost-jump.png" -
timeout 15 ./windpost-player --assets dusk.wpap --demo --at 52 --boxes --png > "$tmp/dusk-player.png"
timeout 15 "$tmp/fresh route/target/windpost-player" --assets dusk.wpap --demo --at 52 --boxes --png | cmp "$tmp/dusk-player.png" -
if cmp -s "$docs/windpost-jump.png" "$tmp/dusk-player.png"; then echo "Player ignored Dusk" >&2; exit 1; fi
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
timeout 15 "$tmp/moteplay" --smoke --png | cmp "$docs/mote-finish.png" -
timeout 15 "$tmp/moteplay" --smoke --record | cmp "$tmp/pond.mote" -
timeout 15 "$tmp/moteplay" --resume "$out/far-lantern.mote" 123 --smoke --record | cmp "$tmp/pond.mote" -
timeout 15 "$tmp/moteplay" --resume "$tmp/detour.mote" 123 --smoke --record | cmp "$tmp/return.mote" -
timeout 15 ./windpost-player --smoke --record | cmp demo.keys -
timeout 15 ./windpost-player --assets dusk.wpap --smoke --record | cmp demo.keys -
timeout 15 ./crossing-player --demo
timeout 15 ./tidewatch-player --smoke
timeout 15 ./firefly-player --smoke --png | cmp "$docs/firefly.png" -
timeout 15 "$tmp/play" --smoke --png | cmp "$docs/firefly.png" -
