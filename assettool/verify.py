"""Exercise the native commands on a Linux filesystem with generated game assets."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import resource
import select
import signal
import subprocess
import sys
import tempfile
import time


TOOL, POST, LOGBOOK = (Path(arg).resolve() for arg in sys.argv[1:])
ROOT = Path(__file__).resolve().parents[1]
OFFLINE = dict(cwd=ROOT, env={**os.environ, "PATH": "", "BLOOD_OFFLINE": "1"})


def run(*args, error=None, **kwargs):
    r = subprocess.run(args, **OFFLINE, capture_output=True, timeout=10, **kwargs)
    if error is None:
        assert r.returncode == 0, (args, r.stderr)
    else:
        assert r.returncode == 1 and error in r.stderr.decode(), (args, r.stderr)
    return r.stdout


def snapshot(folder):
    return {f.name: f.read_bytes() for f in folder.iterdir()}


def destinations(root):
    project = root / "boundaries"
    run(TOOL, "init", "windpost", "83", project)
    alias = root / "alias"
    alias.symlink_to(project)
    link = project / "current"
    for path in (link, alias / "current", project / "sources" / ".." / "current"):
        run(TOOL, "export", project, path, error="outside managed asset builds")
        assert not link.exists()
    run(TOOL, "sync", project)
    original = link.resolve()
    before = snapshot(original)
    alternate = root / "alternate"
    alternate.symlink_to(original)
    for parent in (link, original, alias / "current", alternate):
        run(TOOL, "export", project, parent / "delivery", error="outside managed asset builds")
    assert original == link.resolve() and before == snapshot(original)
    run(TOOL, "export", project, alias / "current-copy")
    assert snapshot(project / "current-copy") == {k: v for k, v in before.items() if k != "index.html"}

    # Linux preserves both names. A lossy argument conversion addresses the wrong one.
    other = root / "project-\ufffd"
    run(TOOL, "init", "windpost", "84", other)
    invalid = os.fsencode(root) + b"/project-\xff"
    os.mkdir(invalid)
    run(TOOL, "sync", invalid, error="expected UTF-8")
    run(TOOL, "export", project, invalid + b"/copy", error="expected UTF-8")
    assert not (other / "current").exists() and not (other / "copy").exists()
    assert os.listdir(invalid) == []


def default_assets(root, game, tool, suffix, key):
    project = root / game
    name = f"{game}.{suffix}"
    run(TOOL, "init", game, key, project)
    run(TOOL, "init", game, key, project, error="already exists")
    run(TOOL, "sync", project)
    current = project / "current"
    expected = run(tool, "pack")
    assert (current / name).read_bytes() == expected
    run(tool, "check-assets", current / name)
    # The real renderer reads the exported pack on the same recorded tick.
    recording = root / f"{game}.run"
    if game == "windpost":
        recording.write_bytes(run(tool, "generate", "42"))
        frame = ["frame", recording, "58"]
        assert run(tool, *frame) == run(tool, "--assets", current / name, *frame)
    else:
        recording.write_bytes(run(tool, "demo", "0"))
        frame = ["frame", recording, "2"]
        assert run(tool, *frame) == run(tool, *frame, current / name)
    previous = current.readlink()
    assert json.loads(run(TOOL, "sync", project))["state"] == "current"
    assert current.readlink() == previous
    export = root / f"{game} export"
    run(TOOL, "export", project, export)
    assert (export / name).read_bytes() == expected
    assert (ROOT / "LICENSE").read_text() in (export / "NOTICES.txt").read_text()
    run(TOOL, "export", project, export, error="already exists")
    copy = root / f"{game} copy"
    run(TOOL, "init", game, key, copy)
    run(TOOL, "sync", copy)
    assert snapshot(copy / "current") == snapshot(current)
    assert snapshot(export) == {k: v for k, v in snapshot(current).items() if k != "index.html"}
    return project


def limit_output():
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))


def reimport(root, project):
    files = project / "sources"
    current = project / "current"
    spec = project / "project.json"
    dusk = root / "dusk.wpap"
    dusk.write_bytes(run(POST, "pack", "dusk"))
    (files / "dusk.png").write_bytes(run(POST, "atlas", dusk))
    (files / "tap.wav").write_bytes(run(POST, "effect", dusk, "stamp"))
    for key, name in [("10", "dusk.png"), ("11", "tap.wav")]:
        run(TOOL, "import", project, key, name, "100", "Windpost Dusk", "MIT", "Synthetic credit")
    run(TOOL, "set-pack", project, "night", "10", "2", "11", "4", "5", "6")
    prior = spec.read_bytes()
    run(TOOL, "set-pack", project, "night", "10", "2", "2", "4", "5", "6", error="repeats asset")
    assert spec.read_bytes() == prior
    plan = json.loads(run(TOOL, "sync", project))
    assert plan["rebuild"] == ["night.wpap"] and plan["reuse"] == ["windpost.wpap"]
    index = json.loads((current / "index.json").read_bytes())
    old = index["entries"][-1]
    assert old["used_by"] == ["night"]
    assert old["key"] == index["packs"][1]["inputs"][2]
    audio = files / "sound" / "new tap.wav"
    audio.parent.mkdir()
    (files / "tap.wav").rename(audio)
    run(TOOL, "status", project, error="tap.wav) used by night")
    run(TOOL, "relink", project, "11", "sound/new tap.wav")
    assert not json.loads(run(TOOL, "sync", project))["rebuild"]
    new = json.loads((current / "index.json").read_bytes())["entries"][-1]
    old["file"]["path"] = "sound/new tap.wav"
    assert old == new
    run(TOOL, "set", project, "11", "50")
    run(TOOL, "set", project, "10", "70")
    baseline = current.resolve()
    before = snapshot(baseline)
    names = set(project.iterdir())
    run(TOOL, "sync", project, error="assettool:", preexec_fn=limit_output)
    assert names == set(project.iterdir()) and current.resolve() == baseline and snapshot(current) == before
    run(TOOL, "sync", project)
    assert snapshot(baseline) == before
    assert run(POST, "pack") == (current / "windpost.wpap").read_bytes()
    run(POST, "check-assets", current / "night.wpap")
    # An art edit changes one pack. Undoing it restores every byte, including
    # the revision in the index and the embedded browser downloads.
    published = snapshot(current)
    art = files / "dusk.png"
    original = art.read_bytes()
    art.write_bytes((files / "sheet.png").read_bytes())
    plan = json.loads(run(TOOL, "sync", project))
    assert plan["rebuild"] == ["night.wpap"] and plan["reuse"] == ["windpost.wpap"]
    assert (current / "night.wpap").read_bytes() != published["night.wpap"]
    art.write_bytes(original)
    run(TOOL, "sync", project)
    assert snapshot(current) == published
    export = root / "revised"
    run(TOOL, "export", project, export)
    text = (export / "NOTICES.txt").read_text()
    assert all(s in text for s in ("sound/new tap.wav", "Windpost Dusk", "MIT", "Synthetic credit"))
    return audio


def failures(project, audio):
    current = project / "current"
    source = audio.read_bytes()
    saved, before = current.resolve(), snapshot(current)
    for data, error in [(b"RIFF", "PCM16"), (bytes(1048577), "1 MiB")]:
        audio.write_bytes(data)
        run(TOOL, "sync", project, error=error)
        assert current.resolve() == saved and snapshot(current) == before
    audio.unlink()
    audio.symlink_to("../jump.wav")
    run(TOOL, "sync", project, error="regular source")
    audio.unlink()
    os.mkfifo(audio)
    run(TOOL, "sync", project, error="regular source")
    audio.unlink()
    audio.hardlink_to(project / "sources" / "jump.wav")
    run(TOOL, "sync", project, error="duplicate source")
    audio.unlink()
    audio.write_bytes(source)
    spec = project / "project.json"
    doc = spec.read_bytes()
    for data in [b"{", b"\xff", b" " * 131073, doc.replace(b'"id": 11', b'"id": 2')]:
        spec.write_bytes(data)
        run(TOOL, "sync", project, error="assettool:")
    spec.write_bytes(doc)
    assert current.resolve() == saved and snapshot(current) == before
    # Recover a missing product and a well-formed pack with the wrong clips.
    (current / "night.wpap").unlink()
    assert json.loads(run(TOOL, "sync", project))["rebuild"] == ["night.wpap"]
    (current / "night.wpap").write_bytes(before["windpost.wpap"])
    assert json.loads(run(TOOL, "sync", project))["rebuild"] == ["night.wpap"]
    assert snapshot(current) == before


@contextmanager
def watcher(project, passes):
    process = subprocess.Popen([TOOL, "watch", project, str(passes)], **OFFLINE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    try:
        yield process
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=5)
        process.stdout.close()
        process.stderr.close()


def read_line(pipe):
    deadline = time.monotonic() + 5
    line = bytearray()
    while len(line) < 65536:
        left = deadline - time.monotonic()
        if left <= 0 or not select.select([pipe], [], [], left)[0]:
            raise TimeoutError("watcher did not finish a line")
        part = os.read(pipe.fileno(), 1)
        if not part:
            raise EOFError("watcher exited before completing a line")
        line.extend(part)
        if part == b"\n":
            return bytes(line)
    raise ValueError("watcher line exceeds test limit")


def watch(project, audio):
    current = project / "current"
    before, raw, stamp = snapshot(current), bytearray(audio.read_bytes()), audio.stat()
    raw[46:48] = b"\xff\x7f"
    saved = current.resolve()
    audio.unlink()
    with watcher(project, 3) as process:
        assert b"missing source" in read_line(process.stderr)
        assert saved == current.resolve()
        audio.write_bytes(raw)
        os.utime(audio, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        stdout, stderr = process.communicate(timeout=8)
        assert process.returncode == 0 and not stderr, stderr
    stale, clean = map(json.loads, stdout.splitlines())
    assert stale["rebuild"] == ["night.wpap"] and "source bytes" in stale["changes"][0]
    assert clean["state"] == "current"
    assert snapshot(saved) == before and saved != current.resolve()
    assert (current / "night.wpap").read_bytes() != before["night.wpap"]
    assert (current / "windpost.wpap").read_bytes() == before["windpost.wpap"]


def retention(project):
    current = project / "current"
    existing = set(project.iterdir())
    seen = [current.resolve()]
    run(TOOL, "set", project, "2", "40")
    with watcher(project, 4) as process:
        for gain in (50, 60, 70, None):
            assert json.loads(read_line(process.stdout))["state"] == "stale"
            deadline = time.monotonic() + 4
            while current.resolve() == seen[-1]:
                assert time.monotonic() < deadline
                time.sleep(0.01)
            seen.append(current.resolve())
            if gain is not None:
                run(TOOL, "set", project, "2", str(gain))
        output, errors = process.communicate(timeout=5)
        assert process.returncode == 0 and not output and not errors, (output, errors)
    assert set(project.iterdir()) == existing | set(seen[-2:])
    assert seen[0].is_dir() and len(set(seen)) == 5


with tempfile.TemporaryDirectory(prefix="framewake-assets-") as folder:
    root = Path(folder)
    destinations(root)
    default_assets(root, "tidewatch", LOGBOOK, "twap", "706")
    windpost = default_assets(root, "windpost", POST, "wpap", "905")
    clip = reimport(root, windpost)
    failures(windpost, clip)
    watch(windpost, clip)
    retention(windpost)
    print("Both default renders and exports reproduced. Relink, recovery and offline watch passed.")
