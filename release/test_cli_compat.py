"""Run with python3 -IB release/test_cli_compat.py ARCHIVE_038 NEW_FRAMEWAKE."""

from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib


def snapshot(root):
    return {p.relative_to(root): p.readlink() if p.is_symlink() else
            None if p.is_dir() else p.read_bytes() for p in root.rglob("*")}


def projects(root, run):
    (root / "file").write_bytes(b"keep")
    (root / "dir").mkdir()
    (root / "dir/workspace.blood").write_bytes(b"edited")
    (root / "empty").mkdir()
    (root / "link").symlink_to("missing")
    for dest in ("file", "dir", "empty", "link", "-game", "", "missing/child"):
        run("new", dest, reject=True)
    run("unknown", reject=True)
    run("new", reject=True)
    run("new", "game", "--template", "unknown", reject=True)
    run("new", "game", "--template", "minimal", "extra", reject=True)

    default = run("new", "My game")
    entries = [
        ("firefly", "headless", "play", "firefly_web", "player.html"),
        ("minimal", "demo", "moteplay", "moteweb", "index.html"),
        ("windpost", "post", "postplay", "postweb", "index.html"),
    ]
    for template, headless, player, wasm, html in entries:
        output = run("new", template, "--template", template)
        project = root / template
        assert project.stat().st_mode & 0o777 == 0o700
        if template == "firefly":
            assert output == default and snapshot(project) == snapshot(root / "My game")
        base = project / "windpost" if template == "windpost" else project
        workspace = (project / "workspace.blood").read_text()
        desktop = "player" if template == "windpost" else "play"
        for folder, name in (("headless", headless), (desktop, player)):
            assert f'entry: "{name}.main"' in (base / folder / "package.blood").read_text()
            assert f"blood run {name}.main --release".encode() in output
            assert (base / folder / "main.blood").read_bytes()
            assert f'"{(base / folder).relative_to(project)}"' in workspace
        web = base / "web"
        assert f'"{web.relative_to(project)}"' in workspace
        manifest = (web / "package.blood").read_text().splitlines()
        assert [line.strip() for line in manifest if line.strip().startswith("name:")] == [f'name: "{wasm}"']
        assert (web / "bridge.blood").read_bytes()
        assert "@@WASM@@" in (web / html).read_text()
        if '"vendor/webexport"' in workspace:
            assert 'entry: "webexport.main"' in (project / "vendor/webexport/package.blood").read_text()
            assert (project / "vendor/webexport/main.blood").read_bytes()
        else:
            assert f'read("{html}")' in (web / "build.mjs").read_text()


def assets(root, run, profile):
    def cli(*args, reject=False):
        return run("assets", profile, *args, reject=reject)

    wind = profile == "windpost"
    magic, width, height = ("WPAP", 240, 24) if wind else ("TWAP", 96, 96)
    keys = "jump stamp fall delivery tile".split() if wind else list("012345")
    data = cli("pack")
    (root / "pack").write_bytes(data)
    assert data.startswith(struct.pack("<4sIII", magic.encode(), 1, width, height))
    counts = struct.unpack_from(f"<{len(keys)}I", data, 16)
    report = f"{magic} {width}x{height}\n"
    pixels = 16 + 4 * len(keys)
    audio = pixels + 4 * width * height
    at = audio
    clips = []
    for key, count in zip(keys, counts):
        report += f"{key} {count} samples\n"
        wav = cli("effect", "pack", key)
        assert count and wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
        assert wav[44:] == data[at:at + 2 * count]
        at += 2 * count
        clips.append(wav)
    assert at == len(data) - 4 and len(set(clips)) == len(keys)
    assert cli("check", "pack") == report.encode()
    png = cli("atlas", "pack")
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and png[16:24] == struct.pack(">II", width, height)

    if wind:
        variant = cli("pack", "dusk")
    else:
        # Change the first TWAP pixel and refresh the trailing checksum.
        changed = bytearray(data[:-4])
        changed[pixels] ^= 1
        variant = changed + struct.pack("<I", zlib.crc32(changed))
    (root / "variant").write_bytes(variant)
    replacement = cli("atlas", "variant")
    assert replacement != png
    (root / "sheet.png").write_bytes(replacement)
    edited = cli("set-atlas", "pack", "sheet.png")
    assert edited[:-4] == data[:pixels] + variant[pixels:audio] + data[audio:-4]
    (root / "edited").write_bytes(edited)
    assert cli("atlas", "edited") == replacement
    (root / "clip.wav").write_bytes(clips[0])
    result = cli("set-effect", "edited", keys[-1], "clip.wav")
    # Only the last count, its PCM samples and the checksum should change.
    expected = edited[:pixels - 4] + struct.pack("<I", counts[0])
    expected += edited[pixels:at - 2 * counts[-1]] + clips[0][44:]
    assert result[:-4] == expected
    (root / "result").write_bytes(result)
    assert cli("effect", "result", keys[-1]) == clips[0]
    assert cli("atlas", "result") == replacement
    assert cli("check", "result") == report.replace(
        f"{keys[-1]} {counts[-1]} samples", f"{keys[-1]} {counts[0]} samples").encode()

    (root / "short").write_bytes(data[:-1])
    invalid = "0" if wind else "6"
    cli("unknown", reject=True)
    cli("pack", "unknown" if wind else "dusk", reject=True)
    cli("check", "short", reject=True)
    cli("atlas", "short", reject=True)
    cli("effect", "pack", invalid, reject=True)
    cli("set-atlas", "pack", "clip.wav", reject=True)
    cli("set-effect", "pack", invalid, "clip.wav", reject=True)
    cli("set-effect", "pack", keys[0], "sheet.png", reject=True)


def usage(message):
    # Only the full generator offers Skyhook projects and the GLB importer.
    return (message.partition(b"\nExperimental GLB profile\n")[0].rstrip()
            .replace(b"|skyhook]", b"]")
            .replace(b"Windpost, Tidewatch and experimental GLB", b"Windpost and Tidewatch"))


def exercise(executable, tmp):
    outputs = {}

    def run(*args, reject=False):
        create = not reject and args[0] == "new" and args[1] != "--help"
        before = snapshot(root)
        proc = subprocess.run([executable, *args], cwd=root, env={"PATH": ""},
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        context = executable, args, proc.returncode, proc.stderr[:160]
        after = snapshot(root)
        if create:
            after = {p: value for p, value in after.items() if p.parts[0] != args[1]}
        assert after == before, context
        if reject:
            assert proc.returncode == 1 and not proc.stdout and proc.stderr.strip(), context
            outputs[args] = usage(proc.stderr) if proc.stderr.startswith(b"Usage:") else proc.stderr
        else:
            assert proc.returncode == 0 and proc.stdout and not proc.stderr, context
            outputs[args] = usage(proc.stdout) if "--help" in args else proc.stdout
        return proc.stdout

    for profile in ("windpost", "tidewatch"):
        root = tmp / profile
        root.mkdir()
        assets(root, run, profile)
    root = tmp / "projects"
    root.mkdir()
    assert b"firefly|windpost|minimal" in run("--help")
    assert b"framewake new DEST" in run("new", "--help")
    assert b"PROFILE set-effect" in run("assets", "--help")
    run("assets", "unknown", "pack", reject=True)
    projects(root, run)
    # Broken output has status 2, separate from invalid requests (1).
    with open("/dev/full", "wb") as full:
        for profile in ("windpost", "tidewatch"):
            args = ("assets", profile, "pack")
            proc = subprocess.run([executable, *args], cwd=root, env={"PATH": ""},
                                  stdout=full, stderr=subprocess.PIPE, timeout=10)
            assert proc.returncode == 2 and b"stdout write failed" in proc.stderr
            outputs[(*args, "/dev/full")] = proc.stderr
    return outputs


def compare(old, new):
    assert old.keys() == new.keys()
    for command, expected in old.items():
        # Require the exact additions to 0.38.0 help, including their order.
        if expected.startswith(b"Usage: framewake new DEST "):
            expected = expected.replace(b"|minimal]", b"|minimal|blank|studio]", 1)
        if command[0] == "assets" and expected.startswith(b"Usage: framewake assets "):
            expected = expected.replace(
                b"\n  tidewatch pack ",
                b"\n  windpost import-bloodsynth PACK FOLDER NAME EVENT_ID [NAME EVENT_ID ...]"
                b"\n  tidewatch pack ", 1)
        assert expected == new[command], f"Output changed for {command}"


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    if not __debug__:
        sys.exit("Run without -O to enable assertions")
    archive, candidate = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    with tempfile.TemporaryDirectory() as tmp:
        kit = Path(tmp).resolve() / "old"
        subprocess.run(["bash", Path(__file__).resolve().with_name("extract_038.sh"), archive, kit],
                       check=True, timeout=60)
        old = exercise(kit / "framewake-linux-x86_64/framewake", Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        new = exercise(candidate, Path(tmp))
    compare(old, new)
    print(f"Matched {len(old)} 2D CLI requests and checked generated entry points (no builds).")
