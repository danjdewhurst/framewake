"""Give two generated games tools for Studio, upgrade them, break them and take them out. Offline.

Usage: tools_verify.py DIRECTORY, which gets the tools and pages for the browser check.
Node.js 24 runs the module of the importer.
"""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(os.environ, BLOOD_OFFLINE="1", BLOOD_WASM_LD=os.environ.get("BLOOD_WASM_LD") or shutil.which("wasm-ld") or "")
WEB = ("--target", "wasm32-unknown-unknown", "--emit", "cdylib", "--release")


def run(*args, cwd=ROOT, refused=None):
    done = subprocess.run([str(a) for a in args], capture_output=True, timeout=900, cwd=cwd, env=ENV)
    if refused is None:
        assert done.returncode == 0, (args, (done.stdout + done.stderr).decode()[-3000:])
    else:
        assert done.returncode == 1 and not done.stdout and refused in done.stderr.decode(), (args, refused, done)
    return done.stdout


def whole(place, *without):
    """The name and digest of each file in a project."""
    return {str(f.relative_to(place)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(place.rglob("*"))
            if f.is_file() and f.relative_to(place).parts[0] not in without}


def edit(path, old, new):
    text = path.read_text()
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new))


# --- Modules that no compiler would make: they crash, hang or lie --------------------------
def number(n):
    out = bytearray()
    while True:
        out.append(n & 127 | (128 if n > 127 else 0))
        n >>= 7
        if not n:
            return bytes(out)


def signed(n):
    out = bytearray()
    while True:
        byte, n = n & 127, n >> 7
        done = (n == 0 and not byte & 64) or (n == -1 and byte & 64)
        out.append(byte | (0 if done else 128))
        if done:
            return bytes(out)


def module(hello, panel=b"", contract=1, code=None, needs=False, before=b""):
    """A tool by hand. `code` takes the place of the answer to a question, and `before` runs first."""
    vec = lambda items: number(len(items)) + b"".join(items)
    section = lambda kind, body: bytes([kind]) + number(len(body)) + body
    const = lambda n: b"\x41" + signed(n)
    HELLO, PANEL, INPUT, OUTPUT = 1024, 8192, 65536, 65536 * 20
    body = lambda text: number(len(text) + 2) + b"\x00" + text + b"\x0b"
    # memory.copy(answer, text, size), and then the size
    say = lambda at, text: b"\x20\x00" + const(at) + const(len(text)) + b"\xfc\x0a\x00\x00" + const(len(text))
    say_panel = b"\x20\x02" + say(PANEL, panel)[2:]
    i, types = b"\x7f", []
    types = [b"\x60\x00\x00", b"\x60\x02" + i * 2 + b"\x01" + i, b"\x60\x00\x01" + i, b"\x60\x04" + i * 4 + b"\x01" + i]
    names = ["__wasm_call_ctors", "blood_alloc", "tool_contract", "tool_hello", "tool_panel"]
    shift = 1 if needs else 0
    # The first and the third request are for the question, so its size says which one it is.
    alloc = b"\x20\x00" + const(1048576) + b"\x46\x04\x7f" + const(OUTPUT) + b"\x05" + const(INPUT) + b"\x0b"
    parts = [section(1, vec(types))]
    if needs:
        parts.append(section(2, vec([b"\x03env\x05fetch\x00\x00"])))
    parts += [
        section(3, vec([bytes([t]) for t in (0, 1, 2, 1, 3)])), section(5, vec([b"\x00" + number(64)])),
        section(7, vec([b"\x06memory\x02\x00"] + [number(len(n)) + n.encode() + b"\x00" + number(k + shift) for k, n in enumerate(names)])),
        section(10, vec([body(b""), body(alloc), body(const(contract)), body(say(HELLO, hello)), body(before + (say_panel if code is None else code))])),
        section(11, vec([b"\x00" + const(at) + b"\x0b" + number(len(text)) + text for at, text in ((HELLO, hello), (PANEL, panel))]))]
    return b"\x00asm\x01\x00\x00\x00" + b"".join(parts)


def tool(path, name, wasm, **more):
    """Write the file without `extend`, so that two programs agree on what is in it."""
    about = dict(format=1, kind="editor", name=name, version="1.0.0", about=f"The tool {name}", contract=1, capabilities=[], targets=["studio"],
                 licence="MIT", licence_file="LICENSE", **more)
    path.write_text(json.dumps(dict(framewake_tool=1, manifest=about, licence_text="MIT", size=len(wasm), crc32=zlib.crc32(wasm), wasm=base64.b64encode(wasm).decode())))


def bad_tools(out):
    hello = lambda name, version="1.0.0": json.dumps(dict(about=dict(name=name, version=version, contract=1, kind="editor"), reads=[])).encode()
    panel = lambda **more: json.dumps(dict(dict(title="Hello", text="", map=None, choices=[]), **more)).encode()
    here = dict(birth_run=1, serial=1)
    tool(out / "plain.fwtool", "plain", module(hello("plain"), panel(text="I do no harm.")))
    tool(out / "crash.fwtool", "crash", module(hello("crash"), code=b"\x00"))
    tool(out / "hang.fwtool", "hang", module(hello("hang"), code=b"\x03\x40\x0c\x00\x0b\x41\x00"))
    # It starts, and says that its answer is longer than the room for it, or not there.
    tool(out / "long.fwtool", "long", module(hello("long"), code=b"\x41" + signed(1 << 30)))
    tool(out / "lie.fwtool", "lie", module(hello("lie"), panel(choices=[dict(name="Win", rows=[dict(entity=here, field=9999, value=dict(I32={"0": 1}))])])))
    tool(out / "other.fwtool", "other", module(hello("plain"), panel()))
    # It has a map for a lantern of Mote, and crashes at the second question.
    drop = dict(name="Drop", x=1, y=2, left=0, top=0, width=320, height=180, marks=[])
    once = b"\x41\x00\x28\x02\x00\x04\x40\x00\x0b\x41\x00\x41\x01\x36\x02\x00"
    tool(out / "drop.fwtool", "drop", module(hello("drop"), panel(title="Drop it", map=drop), before=once))
    # An upgrade that says it is newer, and whose module is not ready for this Studio.
    wrong = module(hello("places", "1.2.0"), panel(), contract=2)
    tool(out / "upgrade.fwtool", "places", wrong)
    edit(out / "upgrade.fwtool", '"version": "1.0.0"', '"version": "1.2.0"')
    tool(out / "needs.fwtool", "needs", module(hello("needs"), panel(), needs=True))
    (out / "half.fwtool").write_bytes((out / "plain.fwtool").read_bytes()[:-40])


# --- Sounds ------------------------------------------------------------------------------------
def wav(path, rate, channels, bits, seconds=.4, longer=False):
    """A falling tone. Each channel has its own loudness."""
    frames, width = int(rate * seconds), bits // 8
    data = bytearray()
    for n in range(frames):
        t = n / rate
        for c in range(channels):
            value = math.exp(-t * 6) * math.sin(2 * math.pi * (700 * t - 500 * t * t)) * .7 / (c + 1)
            whole_number = round(value * ((1 << bits - 1) - 1))
            data += bytes([whole_number + 128]) if bits == 8 else whole_number.to_bytes(width, "little", signed=True)
    form = struct.pack("<HHIIHH", 0xfffe if longer else 1, channels, rate, rate * channels * width, channels * width, bits)
    if longer:
        form += struct.pack("<HHIH", 22, bits, 0, 1) + bytes.fromhex("000000001000800000aa00389b71")
    chunks = b"LIST\x03\x00\x00\x00abc\x00" + b"fmt " + struct.pack("<I", len(form)) + form + b"data" + struct.pack("<I", len(data)) + data
    path.write_bytes(b"RIFF" + struct.pack("<I", len(chunks) + 4) + b"WAVE" + chunks)


SOUNDS = [("Dock Bell.wav", 44100, 2, 16, False), ("old-radio.wav", 11025, 1, 8, False), ("field.wav", 96000, 2, 24, False),
          ("studio take.wav", 192000, 1, 32, False), ("surround.wav", 48000, 6, 16, True), ("longest.wav", 48000, 1, 16, False)]


def importer(place, out, fit):
    """The module for the page and the native program make the same bytes, and two games take them."""
    sounds = place / "sounds"
    sounds.mkdir()
    for name, rate, channels, bits, longer in SOUNDS:
        wav(sounds / name, rate, channels, bits, seconds=.5 if name == "longest.wav" else .4, longer=longer)
    wav(sounds / "too long.wav", 48000, 1, 16, seconds=24001.5 / 48000)
    (sounds / "no.wav").write_bytes(b"RIFF" + b"\x00" * 40)
    made = json.loads(run("node", ROOT / "extensions/fit_test.mjs", ROOT / "target/fit.wasm", *sorted(sounds.iterdir())))
    for name, *_ in SOUNDS:
        new = place / "native.wav"
        said = run(fit, sounds / name, new).decode().strip()
        ours = made[name]
        assert base64.b64decode(ours["file"]) == new.read_bytes() and ours["text"] == said, name
        new.unlink()
    run(fit, sounds / "no.wav", place / "native.wav", refused=made["no.wav"]["text"])
    assert not (place / "native.wav").exists() and "24000 samples" in made["too long.wav"]["text"]

    assets, post, logbook = (place / n for n in ("assettool", "post", "logbook"))
    for program in (assets, post, logbook):
        run("blood", "build", f"{program.name}.main", "--release", "-o", program)
    for game, key, check, suffix, slot in (("windpost", 903, post, "wpap", 2), ("tidewatch", 701, logbook, "twap", 2)):
        project = place / f"{game}-assets"
        run(assets, "init", game, key, project)
        run(assets, "sync", project)
        pack = lambda: next((project / "current").resolve().glob(f"{game}.*"))
        first = pack().read_bytes()
        new = len(json.loads((project / "project.json").read_text())["files"]) + 1
        # The game refuses the recording as it is, and takes what the importer makes of it.
        shutil.copy(sounds / "Dock Bell.wav", project / "sources/bell.wav")
        about = (80, "Synthetic tone", "MIT", "Copyright (c) 2026 Daniel Dewhurst")
        run(assets, "import", project, new, "bell.wav", *about, refused="needs mono 48 kHz PCM16 WAV")
        # Both games also take the longest sound that the importer makes.
        for number_of, source in enumerate(("Dock Bell.wav", "longest.wav"), new):
            name = made[source]["name"]
            (project / "sources" / name).write_bytes(base64.b64decode(made[source]["file"]))
            run(assets, "import", project, number_of, name, *about)
            inputs = json.loads((project / "project.json").read_text())["packs"][0]["inputs"]
            inputs[slot - 1] = number_of
            run(assets, "set-pack", project, game, *inputs)
            run(assets, "sync", project)
            assert pack().read_bytes() != first
            first = pack().read_bytes()
            run(check, "check-assets", pack())
    return made


# --- Two games ------------------------------------------------------------------------------------
def exports(project):
    """Build all that a player gets: the module for Studio, the page and the native archive."""
    target = project / "target"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir()
    run("blood", "build", "projects", *WEB, "-o", target / "game.wasm", cwd=project)
    run("blood", "build", "parcel.main", "--release", "-o", target / "parcel", cwd=project)
    run(target / "parcel", "prepare", "presets.json", target / "game.fwkit", cwd=project)
    run(target / "parcel", "export", target / "game.fwkit", "page", target / "game.html", cwd=project)
    run(target / "parcel", "export", target / "game.fwkit", "check", target / "check.tar", cwd=project)
    return {name: (target / name).read_bytes() for name in ("game.wasm", "game.html", "check.tar")}


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as place:
        place = Path(place)
        extend, fit, framewake = place / "extend", place / "fit", place / "framewake"
        run("blood", "build", "extensions/tool", "--release", "-o", extend)
        run("blood", "build", "extensions/fit/cli", "--release", "-o", fit)
        run("blood", "run", "scaffoldbuild.main", "--release", "--", "--2d", framewake)
        (ROOT / "target").mkdir(exist_ok=True)
        for name in ("places", "fit"):
            run("blood", "build", name, *WEB, "-o", ROOT / f"target/{name}.wasm")
            (out / f"{name}.fwtool").unlink(missing_ok=True)
            run(extend, "pack", ROOT, f"extensions/{name}", ROOT / f"target/{name}.wasm", out / f"{name}.fwtool")
        bad_tools(out)

        # A newer version with another step, made in a copy that has only what a tool needs.
        newer = place / "newer"
        needed = ["draw", "engine", "extensions/desk", "extensions/fit", "extensions/places", "inspection", "sound"]
        for folder in needed:
            shutil.copytree(ROOT / folder, newer / folder, ignore=lambda d, names: [n for n in names if (Path(d) / n).is_dir()])
        (newer / "workspace.blood").write_text(f'Workspace {{ toolchain: "0.0.25", members: {json.dumps(needed)} }}\n')
        (newer / "extensions.json").write_text('{"format":1,"extensions":[],"editor":["extensions/desk","extensions/fit","extensions/places"]}')
        source = newer / "extensions/places/places.blood"
        edit(source, 'name: "places", version: "1.0.0"', 'name: "places", version: "1.1.0"')
        source.write_text(source.read_text().replace("to 8\"", "to 16\"").replace("(n+4)/8*8", "(n+8)/16*16").replace("(n-3)/8*8", "(n-7)/16*16"))
        edit(newer / "extensions/places/extension.json", '"version": "1.0.0"', '"version": "1.1.0"')
        run("blood", "build", "places", *WEB, "-o", newer / "places.wasm", cwd=newer)
        two = out / "places-1.1.0.fwtool"
        two.unlink(missing_ok=True)
        run(extend, "pack", newer, "extensions/places", newer / "places.wasm", two)
        # An importer with a fault: what it makes is half a sound.
        edit(newer / "extensions/fit/fit.blood", "bytes: move file", "bytes: file[..40].to_vec()")
        edit(newer / "extensions/fit/fit.blood", 'name: "fit", version: "1.0.0"', 'name: "fit", version: "1.1.0"')
        edit(newer / "extensions/fit/extension.json", '"version": "1.0.0"', '"version": "1.1.0"')
        run("blood", "build", "fit", *WEB, "-o", newer / "fit.wasm", cwd=newer)
        half = out / "fit-1.1.0.fwtool"
        half.unlink(missing_ok=True)
        run(extend, "pack", newer, "extensions/fit", newer / "fit.wasm", half)
        # Without a package that it needs, the tool is not packed, and the reason has the way.
        (newer / "inspection").rename(newer / "elsewhere")
        edit(newer / "workspace.blood", '"inspection", ', "")
        run(extend, "pack", newer, "extensions/places", newer / "places.wasm", place / "no.fwtool", refused="inspection is not in this project: places > inspection")

        made = importer(place, out, fit)

        # Two games of somebody else. One gets tools, and no file of the other one changes.
        sled, other = place / "my sled", place / "other"
        for project in (sled, other):
            run(framewake, "new", project, "--template", "studio", cwd=place)
        plain, before, idle = exports(sled), whole(sled, "target"), whole(other)
        run(extend, "install", sled, out / "places.fwtool")
        run(extend, "install", sled, out / "fit.fwtool")
        one = whole(sled, "target")
        assert {k: v for k, v in one.items() if not k.startswith("studio-tools")} == before
        assert exports(sled) == plain
        assert not any(word in data for data in plain.values() for word in (b"studio-tools", b"framewake_tool", b"tool_panel", b"tool_convert"))

        # What cannot work never gets in. What only shows when it runs is for Studio to stop.
        for name, why in (("half", "not a whole"), ("needs", "needs env.fetch from outside"),
                          ("upgrade", "The module of places is for contract 2, and its manifest says 1")):
            run(extend, "install", sled, out / f"{name}.fwtool", refused=why)
        contract = place / "contract.fwtool"
        contract.write_bytes(two.read_bytes().replace(b'"contract":1', b'"contract":2'))
        run(extend, "install", sled, contract, refused="Get a build of it for this Studio")
        assert whole(sled, "target") == one
        # A folder that is a link leads to another project, so nothing there changes.
        (other / "studio-tools").symlink_to(sled / "studio-tools")
        for words in (("install", other, two), ("remove", other, "places"), ("studio", other, ROOT / "README.md", place / "no.html")):
            run(extend, *words, refused="studio-tools is not a folder of this project")
        (other / "studio-tools").unlink()
        assert whole(sled, "target") == one and whole(other) == idle
        said = run(extend, "install", sled, two).decode()
        assert "To go back, install studio-tools/places-1.0.0.fwtool" in said
        assert b"places 1.1.0" in run(extend, "tools", sled)
        run(extend, "install", sled, sled / "studio-tools/places-1.0.0.fwtool")
        assert {k: v for k, v in whole(sled, "target").items() if "1.1.0" not in k} == one

        page = ROOT / "target/framewake.html"
        if page.exists():
            stock = page.read_bytes()
            run(extend, "studio", sled, page, out / "studio.html")
            # The same page for a project that took a tool which hangs. It is how to get out again.
            run(extend, "install", sled, out / "hang.fwtool")
            run(extend, "studio", sled, page, out / "trouble.html")
            run(extend, "remove", sled, "hang")
            assert page.read_bytes() == stock
        for name in ("places", "fit"):
            run(extend, "remove", sled, name)
        assert whole(sled, "target") == before and whole(other) == idle
        shutil.copy(sled / "target/game.wasm", out / "sled.wasm")
        for name, *_ in SOUNDS:
            shutil.copy(place / "sounds" / name, out / name)
            (out / made[name]["name"]).write_bytes(base64.b64decode(made[name]["file"]))
    print("Two games: tools came, changed and left. Exports are the same bytes, and the other game has no new byte.")
    print(f"The importer made the same {len(SOUNDS)} sounds on Linux and in Wasm, and Windpost and Tidewatch play one of them.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve())
