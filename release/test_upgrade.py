"""Upgrade edited games made with the published 0.38.0 Linux generator."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
# Game package, headless command, player, Wasm package, web output stem.
GAMES = {
    "minimal": ("mote", "demo", "moteplay", "moteweb", "mote"),
    "firefly": ("game", "headless", "play", "firefly_web", "firefly"),
    "windpost": ("windpost", "post", "postplay", "postweb", "windpost"),
}


def run(folder, *args, fails=False, clean=False):
    result = subprocess.run(args, cwd=folder, env={"PATH": ""} if clean else None,
                            capture_output=True, timeout=180)
    if result.returncode != int(fails):
        sys.stderr.buffer.write(result.stdout[-1500:] + result.stderr[-1500:])
        raise RuntimeError(f"{folder.name}: {args} exited {result.returncode}")
    return result.stdout + result.stderr if fails else result.stdout


def snapshot(folder):
    entries = {}
    for p in folder.rglob("*"):
        assert not p.is_symlink() and (p.is_file() or p.is_dir()), p
        entries[p.relative_to(folder)] = hashlib.sha256(p.read_bytes()).digest() if p.is_file() else None
    return entries


def edit(folder, name):
    game = folder / ("windpost/game" if name == "windpost" else "game")
    shutil.copyfile(HERE / "upgrade" / f"{name}_tests.blood", game / "migration_tests.blood")
    result = run(folder, "blood", "test", GAMES[name][0], "--engine", "native", "--dev",
                 "-k", "upgrade fixture", fails=True)
    assert b"assert failed" in result and b"migration_tests.blood:" in result

    def replace(file, before, after):
        path = game / file
        text = path.read_text()
        assert text.count(before) == 1
        path.write_text(text.replace(before, after))

    if name == "minimal":
        replace("game.blood", "up: tick < 28 ||", "up: tick < 28 || tick == 62 ||")
        replace("game.blood", "down: tick >= 28 && tick < 58",
                "down: (tick >= 28 && tick < 58) || tick == 63")
    elif name == "firefly":
        replace("game.blood", "(1150, 128, 28)", "(1150, 128, 40)")
    else:
        depth = "let depth = std.num.min(edge + 1, 3i32)"
        replace("islands.blood", depth, depth + "\n            if x == 1 { depth = 3 }")


def build(folder, name):
    _, console, player, wasm, stem = GAMES[name]
    web = "windpost/web" if name == "windpost" else "web"
    run(folder, "blood", "check")
    run(folder, "blood", "lint")
    for mode in [("--dev",), ("--release",), ("--release", "--guard")]:
        result = run(folder, "blood", "test", "--engine", "native", *mode)
        print(folder.name, *mode, result.decode().strip(), flush=True)
    for command in [console, player]:
        run(folder, "blood", "build", f"{command}.main", "--release", "-o", f"target/{command}")
    run(folder, "blood", "build", wasm, "--target", "wasm32-unknown-unknown",
        "--emit", "cdylib", "--release", "-o", f"target/{stem}.wasm")
    run(folder, "node", f"{web}/build.mjs")
    if (folder / "vendor/webexport").is_dir():
        run(folder, "blood", "run", "webexport.main", "--", stem)
    assert (folder / f"target/{stem}.html").stat().st_size > 0


def play(folder, name, save):
    # Save files with the 0.38 game only. The trial must load those same files
    # and reproduce them independently from the edited sources.
    def recording(path, data):
        if save:
            with (folder / path).open("xb") as out:
                out.write(data)
        assert (folder / path).read_bytes() == data

    if name == "minimal":
        data = run(folder, "target/demo", "--record")
        recording("edited.mote", data)
        report = run(folder, "target/demo", "--compare", "edited.mote")
        assert json.loads(report)["equal"] and json.loads(report)["original_end"] == 124
        pose = json.loads(run(folder, "target/demo", "--inspect", "edited.mote", "63"))["original"]
        assert (pose["x"], pose["y"], pose["lit"]) == (150, 134, 1)
        assert run(folder, "target/moteplay", "--smoke", "--record") == data
        print(run(folder, "node", "web/parity.mjs", "edited.mote").decode().strip())
        return report
    if name == "firefly":
        flight = json.loads(run(folder, "target/headless", "--demo"))
        flight["inputs"] = flight["inputs"][:1105] + "." * 95
        recording("edited.json", json.dumps(flight).encode())
        report = run(folder, "target/headless", "--inspect", "edited.json")
        assert b"tick 1200, Status.Won, score 11/12, firefly at (64, 92)" in report
        png = run(folder, "target/play", "--smoke", "--png")
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        print(run(folder, "node", "web/parity.mjs", "target/play", "target/firefly.wasm").decode().strip())
        return report, png
    recording("edited.fwtm", run(folder, "target/post", "generate", "42"))
    recording("demo.keys", run(folder, "target/post", "demo"))
    recording("edited.route", run(folder, "target/post", "route", "edited.fwtm", "demo.keys"))
    report = run(folder, "target/post", "inspect", "edited.route", "47")
    assert b"Status.Running, position (145, 147)" in report
    run(folder, "sh", "windpost/headless/smoke.sh", "target/post")
    run(folder, "sh", "windpost/player/smoke.sh", "target/postplay")
    print(run(folder, "node", "windpost/web/parity.mjs", "target/post").decode().strip())
    return report


def check_game(root, archive, old, new, name):
    source, fresh, trial = (root / f"{name} {suffix}" for suffix in ("original", "fresh", "trial"))
    run(root, old, "new", source, "--template", name, clean=True)
    run(root, new, "new", fresh, "--template", name, clean=True)
    old_cache = str(root / f"{name}-old-cache")
    os.environ["XDG_CACHE_HOME"] = old_cache
    edit(source, name)
    build(source, name)
    result = play(source, name, save=True)
    (source / ".local data").write_bytes(b"\xff\x00")
    for ignored in (".git", ".blood", "target"):
        (source / ignored).mkdir(exist_ok=True)
        (source / ignored / "keep").write_bytes(b"local")
    original = snapshot(source)

    def upgrade(*, reject=None):
        output = run(root, "bash", HERE / "upgrade_038.sh", archive, new, name,
                     source, trial.name, fails=reject is not None)
        if reject:
            assert reject in output, output
        assert not list(root.glob(".framewake-upgrade.*"))

    trial.symlink_to(root / "absent")
    upgrade(reject=b"Destination already exists")
    assert trial.is_symlink()
    trial.unlink()
    via_link = root / f"{name} links"
    via_link.mkdir()
    (via_link / "project").symlink_to(source, target_is_directory=True)
    (via_link / trial.name).write_bytes(b"another game")
    output = run(via_link, "bash", HERE / "upgrade_038.sh", archive, new, name,
                 "project/.", trial.name, fails=True)
    assert b"actual project directory" in output and not trial.exists()
    assert (via_link / trial.name).read_bytes() == b"another game"
    (source / "vendor").rename(source / "Vendor")
    upgrade(reject=b"Conflict in vendor")
    assert not trial.exists()
    (source / "Vendor").rename(source / "vendor")
    shared = {"vendor"}
    if name == "windpost":
        shared.update(("studio", "LICENSE"))
    for part in shared | {"workspace.blood"}:
        path = source / part
        if path.is_dir():
            path = next(p for p in path.rglob("*") if p.is_file())
        data = path.read_bytes()
        path.write_bytes(data + b"// customized\n")
        upgrade(reject=f"Conflict in {part}".encode())
        assert not trial.exists() and path.read_bytes() == data + b"// customized\n"
        path.write_bytes(data)
    if name == "windpost":
        notice = source / "LICENSE"
        data = notice.read_bytes()
        notice.unlink()
        notice.mkdir()
        (notice / "LICENSE").write_bytes(data)
        upgrade(reject=b"Conflict in LICENSE")
        assert not trial.exists()
        (notice / "LICENSE").unlink()
        notice.rmdir()
        notice.write_bytes(data)
    link = source / "local link"
    link.symlink_to(source / "workspace.blood")
    upgrade(reject=b"Link or special file")
    assert not trial.exists() and link.is_symlink()
    link.unlink()
    os.mkfifo(link)
    upgrade(reject=b"Link or special file")
    assert not trial.exists() and link.is_fifo()
    link.unlink()

    if name == "minimal":
        # Fail the final rename after staging a populated read-only directory.
        saved = source / "read only"
        saved.mkdir()
        (saved / "keep").write_bytes(b"private")
        saved.chmod(0o555)
        try:
            long_name = "x" * (os.pathconf(root, "PC_NAME_MAX") + 1)
            output = run(root, "bash", HERE / "upgrade_038.sh", archive, new, name,
                         source, long_name, fails=True)
            assert b"mv:" in output and not list(root.glob(".framewake-upgrade.*"))
            assert saved.stat().st_mode & 0o777 == 0o555
            assert (saved / "keep").read_bytes() == b"private"
        finally:
            saved.chmod(0o755)
        shutil.rmtree(saved)
    upgrade()
    shared.add("workspace.blood")
    expected = {p: digest for p, digest in original.items()
                if p.parts[0] not in shared | {".git", ".blood", "target"}}
    expected.update({p: digest for p, digest in snapshot(fresh).items() if p.parts[0] in shared})
    bundle = Path("studio/bundle.mjs" if name == "windpost" else "vendor/studio/bundle.mjs")
    expected[bundle] = original[bundle]
    if name == "windpost":
        # Every other required function must survive, including post_explain.
        contract = Path("vendor/webexport/wasm.blood")
        current = (fresh / contract).read_bytes()
        assert b" post_explain " in current
        for symbol in (b" post_jump", b" post_reduce_jump"):
            assert current.count(symbol) == 1
            current = current.replace(symbol, b"")
        expected[contract] = hashlib.sha256(current).digest()
    assert expected[Path("vendor/engine/clock.blood")] != original[Path("vendor/engine/clock.blood")]
    assert snapshot(trial) == expected
    upgrade(reject=b"Destination already exists")
    assert snapshot(trial) == expected
    os.environ["XDG_CACHE_HOME"] = str(root / f"{name}-new-cache")
    build(trial, name)
    assert play(trial, name, save=False) == result
    if name == "windpost":
        # The old workshop still needs post_explain. An incomplete bridge
        # must not replace the last playable page, even after a fresh build.
        page = trial / "target/windpost.html"
        saved = page.read_bytes()
        bridge = trial / "windpost/web/bridge.blood"
        source_text = bridge.read_text()
        assert source_text.count('@export("post_explain")') == 1
        bridge.write_text(source_text.replace('@export("post_explain")', '@export("post_explain_next")'))
        run(trial, "blood", "build", "postweb", "--target", "wasm32-unknown-unknown",
            "--emit", "cdylib", "--release", "-o", "target/windpost.wasm")
        error = run(trial, "blood", "run", "webexport.main", "--", "windpost", fails=True)
        assert b"Missing Wasm function: post_explain" in error and page.read_bytes() == saved
    # Discard even a damaged trial. No restoring or rebuilding the old game.
    (trial / "workspace.blood").write_bytes(b"broken")
    shutil.rmtree(trial)
    os.environ["XDG_CACHE_HOME"] = old_cache
    assert snapshot(source) == original
    assert play(source, name, save=False) == result
    assert snapshot(source) == original
    print(f"{name} upgrade and rollback passed", flush=True)


def main():
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit("usage: python3 -IB release/test_upgrade.py ARCHIVE_038 NEW_FRAMEWAKE")
    archive, new = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    os.environ.update(BLOOD_OFFLINE="1", BLOOD_NO_VERDICT_CACHE="1",
                      SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    os.environ.pop("DISPLAY", None)
    os.environ.pop("BLOOD_CPU", None)
    os.environ.setdefault("BLOOD_WASM_LD", shutil.which("wasm-ld") or "wasm-ld")
    with tempfile.TemporaryDirectory(prefix="framewake-upgrade-") as tmp:
        root = Path(tmp).resolve()
        assert run(root, "blood", "--version").startswith(b"blood 0.0.25 ")
        run(root, "bash", HERE / "extract_038.sh", archive, "kit")
        old = root / "kit/framewake-linux-x86_64/framewake"
        (root / "wrong.tar.gz").write_bytes(b"wrong download")
        output = run(root, "bash", HERE / "extract_038.sh", "wrong.tar.gz", "wrong", fails=True)
        assert b"Expected the published Framewake 0.38.0" in output
        for name in GAMES:
            # Retain both build caches until rollback, then release them
            # before qualifying the next template.
            with tempfile.TemporaryDirectory(prefix=name + "-", dir=root) as scratch:
                check_game(Path(scratch), archive, old, new, name)


if __name__ == "__main__":
    main()
