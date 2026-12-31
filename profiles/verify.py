"""Build the committed 2D sources twice, audit the exports and run Linux players."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import zlib


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = "profiles/project.json"
GAMES = {"mote": (1, 137), "crossing": (2, 177)}
OFFLINE = {"PATH": "", "BLOOD_THREADS": "2", "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}


def run(*args, cwd=ROOT, env=None, data=b"", fail=False, timeout=15):
    result = subprocess.run(args, cwd=cwd, env=env, input=data, capture_output=True, timeout=timeout)
    if fail:
        assert result.returncode in (1, 2), (args, result.returncode, result.stderr[-512:])
        return result
    assert result.returncode == 0, (args, result.returncode, result.stderr[-1024:])
    return result.stdout


def build(out, commit, direct):
    # Rebuild the CLI itself. Each pass gets its own sources, objects and cache.
    cache_root = os.environ.get("XDG_CACHE_HOME") or out
    with TemporaryDirectory(dir=out) as scratch, TemporaryDirectory(dir=cache_root) as cache:
        work = Path(scratch)
        src = work / "src"
        run("bash", "release/source.sh", "--2d", commit, src, timeout=120)
        assert (src / SAMPLE).read_bytes() == (ROOT / SAMPLE).read_bytes()
        env = dict(os.environ, BLOOD_OFFLINE="1", BLOOD_OBJ_CACHE="0", XDG_CACHE_HOME=cache,
                   TMPDIR=scratch, BLOOD_WASM_LD=shutil.which("wasm-ld"))

        def command(*args):
            return run(*args, cwd=src, env=env, timeout=600)

        parcel = work / "parcel"
        command("blood", "build", "parcel.main", "--release", "-o", parcel)
        project = json.loads(command(parcel, "list", SAMPLE))
        assert project == json.loads((src / SAMPLE).read_bytes())
        if direct:
            command("blood", "build", "doorway.main", "--release", "-o", out / "reference")
            native_symbols(work, out, project, command)
        else:
            command(parcel, "prepare", SAMPLE, out / "game.fwkit")
            shutil.copyfile(parcel, out / "parcel")
            (out / "parcel").chmod(0o755)
            # Test the editor from this snapshot, independently of any
            # generated pages or game recordings in the developer's tree.
            command("blood", "build", "studio", "--target", "wasm32-unknown-unknown",
                    "--emit", "cdylib", "--release", "-o", "target/studio.wasm")
            command("blood", "run", "webexport.main", "--", "studio")
            shutil.copyfile(src / "target/framewake.html", out / "framewake.html")
        for preset in project["presets"]:
            name = preset["name"]
            file = name + (".html" if preset["target"] == "html" else ".tar")
            if direct:
                command(parcel, "build", SAMPLE, name, out / file)
            else:
                command(parcel, "export", out / "game.fwkit", name, work / file)
                a, b = (out / file).read_bytes(), (work / file).read_bytes()
                assert members(out / file)["manifest.json"] == members(work / file)["manifest.json"], file
                assert a == b, file
                print(hashlib.sha256(a).hexdigest(), file, len(a), flush=True)
        return project


def members(path):
    files = {}
    if path.suffix == ".tar":
        with tarfile.open(path, mode="r:") as tar:
            for item in tar:
                assert item.isfile() and item.name not in files and "/" not in item.name
                assert item.uid == item.gid == item.mtime == 0
                assert item.mode == (0o755 if item.name == "play" else 0o644)
                files[item.name] = tar.extractfile(item).read()
        assert path.read_bytes()[-1024:] == bytes(1024)
    else:
        html = path.read_text()
        pattern = r'<script type="application/octet-stream" id="([^"]+)">([^<]+)</script>'
        for name, value in re.findall(pattern, html):
            assert name not in files
            files[name] = base64.b64decode(value, validate=True)
    return files


def licences(project, preset):
    lib = Path(shutil.which("blood")).resolve().parent
    data = b"Framewake\n" + (ROOT / "LICENSE").read_bytes() + b"\nBlood 0.0.25"
    for name in ["LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"]:
        data += b"\n" + (lib / name).read_bytes()
    text = "\n\n" + project["title"] + "\n"
    for game in preset["assets"]:
        text += f"\n{game} · level layouts, door artwork and recorded route\n"
        text += "Framewake · Copyright (c) 2026 Daniel Dewhurst · MIT (see above)\n"
    credits = {row["name"]: row["text"] for row in project["credits"]}
    for name in preset["notices"]:
        text += f"\n{name}\n{credits[name]}\n"
    return data + text.encode()


def audit(out, project, preset):
    web = preset["target"] == "html"
    name = preset["name"]
    files = members(out / (name + (".html" if web else ".tar")))
    expected = ["engine.wasm" if web else "play", "NOTICES.txt"]
    for game in preset["assets"]:
        expected += [game + ".fwrn", game + "-1.fwlb", game + "-2.fwlb"]
    assert set(files) == {*expected, "manifest.json"}
    rows = [dict(name=n, size=len(files[n]), sha256=hashlib.sha256(files[n]).hexdigest()) for n in expected]
    assert json.loads(files["manifest.json"]) == dict(schema=1, title=project["title"], preset=preset, files=rows)
    assert files["NOTICES.txt"] == licences(project, preset)
    for game in preset["assets"]:
        route = run(out / "reference", game, "record")
        assert files[game + ".fwrn"] == route
        for key in (1, 2):
            data = files[f"{game}-{key}.fwlb"]
            assert len(data) <= 8192 and zlib.crc32(data[:-4]) == int.from_bytes(data[-4:], "little")
            header = struct.unpack_from("<4sIQQQQQ", data)
            assert header == (b"FWLB", 1, GAMES[game][0], key, 1, key+10, 1)
    if web:
        assert files["engine.wasm"].startswith(b"\0asm\1\0\0\0")
        return
    target = out / name
    target.mkdir()
    for file, data in files.items():
        (target / file).write_bytes(data)
    (target / "play").chmod(0o755)
    sections = run("readelf", "-SW", target / "play")
    assert (b".debug_info" in sections) == preset["symbols"]
    assert b"libSDL" not in run("readelf", "-d", target / "play")
    for threads in ("1", "2"):
        final = run("./play", "--smoke", cwd=target, env=dict(OFFLINE, BLOOD_THREADS=threads))
        states = list(map(json.loads, final.splitlines()))
        assert [v["game"] for v in states] == preset["assets"]
        for item in states:
            assert item["boundary"] == item["end"] == GAMES[item["game"]][1]
            assert item["level"] == 1 and item["reserved"] == 7120 and not item["pending"]


def native_symbols(work, out, project, command):
    # Keep debug paths in the temporary tree. Only the standard stripped
    # Linux presets are compared across checkout locations.
    preset = dict(name="debug", target="headless", symbols=True, assets=["mote"],
                  notices=[], features=[], budget=22432)
    local = dict(project, presets=[preset])
    source = work / "debug.json"
    source.write_text(json.dumps(local))
    shutil.copy2(out / "reference", work / "reference")
    command(work / "parcel", "build", source, "debug", work / "debug.tar")
    audit(work, local, preset)
    run("./play", "--trace", cwd=work / "debug", env=OFFLINE, fail=True)


def compare(out):
    data = run("./play", "--trace", cwd=out / "check", env=OFFLINE)
    expected = []
    for game, (_, ticks) in GAMES.items():
        route = (out / "check" / (game + ".fwrn")).read_bytes()
        raw = run(out / "reference", game, "trace", data=route)
        events = list(map(json.loads, raw.splitlines()))
        assert [v["at"]["boundary"] for v in events] == list(range(ticks + 1))
        expected += [dict(game=game, level=v["room"], boundary=i, x=v["x"], y=v["y"], manual=False)
                     for i, v in enumerate(events)]
    assert list(map(json.loads, data.splitlines())) == expected
    (out / "trace.jsonl").write_bytes(data)
    run("./play", "--trace", cwd=out / "window", env=OFFLINE, fail=True)


def refusal(out):
    with TemporaryDirectory(dir=out) as directory:
        work = Path(directory)
        shutil.copytree(out / "check", work, dirs_exist_ok=True)
        path = work / "mote-2.fwlb"
        replacement = path.read_bytes()
        for bad in (None, b"", replacement[:-1], replacement + bytes(8192), (work / "mote-1.fwlb").read_bytes()):
            if bad is None:
                path.unlink()
            else:
                path.write_bytes(bad)
            result = run("./play", "--trace", cwd=work, env=OFFLINE, fail=True)
            assert b"mote-2.fwlb at boundary 40" in result.stderr
            assert result.stdout.splitlines() == (out / "trace.jsonl").read_bytes().splitlines()[:41]
        path.unlink()
        path.symlink_to(out / "check" / path.name)
        run("./play", "--smoke", cwd=work, env=OFFLINE, fail=True)
        path.unlink()
        path.write_bytes(replacement)
        for name in ["manifest.json", "NOTICES.txt", "mote.fwrn", "crossing-1.fwlb"]:
            path = work / name
            data = path.read_bytes()
            path.write_bytes(data[:len(data)//2])
            run("./play", "--smoke", cwd=work, env=OFFLINE, fail=True)
            path.write_bytes(data)
        run("./play", "--smoke", cwd=work, env=OFFLINE)
        protected = work / "keep.tar"
        protected.write_bytes(b"keep")
        alias = work / "alias"
        alias.symlink_to(protected)
        for file in [alias, protected]:
            run(out / "parcel", "export", out / "game.fwkit", "check", file, fail=True)
            assert protected.read_bytes() == b"keep" and alias.is_symlink()
        bad = work / "bad.fwkit"
        bad.write_bytes((out / "game.fwkit").read_bytes()[:-10])
        run(out / "parcel", "export", bad, "window", work / "bad.tar", fail=True)
        run(out / "parcel", "build", SAMPLE, "unknown", work / "bad.tar", fail=True)
        assert not (work / "bad.tar").exists()


def desktop(out, captures):
    # The existing deterministic SDL device checks every texture update is
    # presented exactly once. Compare the actual final upload with #446.
    with TemporaryDirectory(dir=out) as directory:
        work = Path(directory)
        shutil.copytree(out / "window", work, dirs_exist_ok=True)
        run("clang", "-std=c11", "-shared", "-fPIC", ROOT / "desktop/device.c",
            "-o", work / "libSDL2-2.0.so.0")
        route = (work / "crossing.fwrn").read_bytes()

        def check(events, at, recording=route, capture=False, **options):
            frame = run(out / "reference", "crossing", "frame", str(at), data=recording)
            for count in ("1", "2"):
                env = dict(OFFLINE, LD_LIBRARY_PATH=directory, HZ="60", PHASE="0", PULL="0",
                           EVENTS=events, CAPTURE_LAST="1", BLOOD_THREADS=count)
                env.update(options)
                result = subprocess.run(["./play"], cwd=work, env=env, capture_output=True, timeout=15, check=True)
                if "TRACE_FLIGHTS" in options:
                    # Initial frame, door, then an expose before quitting inside the wait.
                    assert b"presents 3 " in result.stderr, (events, count, result.stderr)
                rgba = (work / "device.rgba").read_bytes()
                assert rgba == frame, (events, at, count)
            if captures and capture:
                def chunk(tag, data):
                    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

                rows = b"".join(b"\0" + rgba[i:i+1920] for i in range(0, len(rgba), 1920))
                header = struct.pack(">IIBBBBB", 480, 270, 8, 6, 0, 0, 0)
                png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows))
                (captures / "profiles-native-after.png").write_bytes(png + chunk(b"IEND", b""))

        check("0:17,0:15,0:6,1:41,", 56)   # N, L, cancel during the read
        check("0:17,0:15,1:6,2:41,", 56)   # Cancel after staging
        check("0:17,0:15,1:513,2:41,", 56) # Lose focus after staging
        check("0:17,0:15,1:8,2:41,", 57, capture=True)
        check("0:17,0:15,0:515,0:41,", 56, TRACE_FLIGHTS="1") # Redraw during read
        check("0:17,0:15,1:515,1:41,", 56, TRACE_FLIGHTS="1") # Redraw while ready
        check("0:17,0:23,0:8,0:-79,0:6,1:41,", 56)   # Release then cancel, same batch
        check("0:17,0:23,0:8,0:-79,0:513,1:41,", 56) # Release then focus loss
        # At 29 Hz the first frame owes one tick. Cancel the automatic
        # load in the second event batch, resume and spend it with no new time.
        check("0:17,0:44,1:0,1:6,2:44,3:41,", 57, HZ="29")
        check("0:17,0:44,6:41,", 58, HZ="59")   # Two due ticks across the door in 84 ms
        check("0:17,0:44,3:41,", 58, BURST="1") # Same ticks with a 75 + 9 ms burst
        check("0:17,1:44,2:41,", 56, BURST="1") # Resume after a paused 75 ms
        check("0:17,1:23,2:41,", 56, BURST="1") # Take control after the same pause
        check("2:44,3:-44,4:44,5:41,", 2, HZ="10") # Resume with two ticks owed
        check("3:44,4:-44,4:44,6:41,", 1) # Resume with 33 ms of a tick
        check("0:17,0:23,0:8,1:41,", 57)  # Take control and enter
        check("0:23,0:79,2:-79,3:41,", 1) # Tap Right between ticks
        # Pausing clears both the held direction and the unsampled tap,
        # even with key releases and a second Space in the same event batch.
        neutral = run(out / "reference", "crossing", "fork", "0", "2", "0", data=route)
        check("0:23,0:79,0:44,0:-79,0:-44,0:44,3:41,", 1, recording=neutral)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the verified sample")
    parser.add_argument("--captures", type=Path, help="Existing directory for the Linux frame")
    args = parser.parse_args()
    out = args.output.resolve()
    if not __debug__:
        parser.error("Run without Python optimisation to enable assertions.")
    assert run("blood", "--version").split()[:2] == [b"blood", b"0.0.25"]
    out.mkdir(parents=True)
    commit = run("git", "rev-parse", "HEAD").decode().strip()
    print("Building two separate release source trees at", commit, flush=True)
    project = build(out, commit, True)
    packaged = build(out, commit, False)
    assert packaged == project
    for preset in project["presets"]:
        audit(out, project, preset)
    compare(out)
    refusal(out)
    desktop(out, args.captures)
    print("Verified all files, licences and native smoke tests. Check pocket.html with play_test.py.")


if __name__ == "__main__":
    main()
