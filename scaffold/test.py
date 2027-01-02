"""Exercise the release binary away from its build tree."""

import ctypes
import json
import os
import platform
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
TWO_D = __name__ == "__main__" and sys.argv[1:2] == ["--2d"]
PROFILE = "commands_2d.txt" if TWO_D else "commands_full.txt"
TEMPLATES = ("windpost.txt", "minimal.txt", "blank.txt", "studio.txt") + (() if TWO_D else ("skyhook.txt",))
COMMON_COMMANDS = "file cli/assets.blood\n"
PROFILE_COMMANDS = "file workspace.blood\nfile cli/package.blood\n"


def supports_sdl():
    # The desktop host uses SDL_GetTicks64, added in SDL 2.0.18.
    try:
        sdl = ctypes.CDLL("libSDL2-2.0.so.0")
    except OSError:
        return False
    return hasattr(sdl, "SDL_GetTicks64")


class SourceInventory(unittest.TestCase):
    def test_source_inventory(self):
        root = HERE.parent
        sources = dict(line.split() for line in (HERE / "files.txt").read_text().splitlines())
        for name in ("RETRY.md", "assist.blood.example", "retry.blood", "retry.py", "retry_tests.py"):
            self.assertEqual(sources.get("starter/" + name), name)
        for package in ("engine", "desktop", "draw", "sound"):
            for source in (root / package).glob("*.blood"):
                if not source.name.endswith("_tests.blood"):
                    self.assertIn(source.relative_to(root).as_posix(), sources)
        for source in (root / "starter").glob("*/*"):
            if source.suffix in {".blood", ".html", ".css", ".mjs", ".py"}:
                self.assertIn(source.relative_to(root).as_posix(), sources)

        windpost = dict(line.split() for line in (HERE / "windpost.txt").read_text().splitlines())
        self.assertEqual(windpost["LICENSE"], "LICENSE")
        for source in (root / "windpost").glob("*/*"):
            if source.suffix in {".blood", ".html", ".css", ".mjs", ".py", ".sh"}:
                name = source.relative_to(root).as_posix()
                self.assertEqual(windpost.get(name), name)

        minimal = dict(line.split() for line in (HERE / "minimal.txt").read_text().splitlines())
        self.assertEqual(minimal["minimal/README.md"], "README.md")
        self.assertEqual(minimal["LICENSE"], "vendor/LICENSE")
        for manifest in (minimal, sources):
            self.assertEqual(manifest["studio/frames.mjs"], "vendor/studio/frames.mjs")
        for manifest in (minimal, sources, windpost):
            self.assertEqual(manifest["webexport/main.blood"], "vendor/webexport/main.blood")
        for source in (root / "minimal").glob("*/*"):
            if source.suffix in {".blood", ".html", ".css", ".mjs", ".py"}:
                self.assertEqual(minimal.get(source.relative_to(root).as_posix()),
                                 source.relative_to(root / "minimal").as_posix())

        blank = [
            ("LICENSE", "vendor/LICENSE"), (".gitignore", ".gitignore"),
            ("scaffold/blank.in", "workspace.blood"), ("scaffold/blank.md", "README.md"),
            ("scaffold/blank_game.in", "game/package.blood"),
            ("scaffold/blank_clock.in", "game/clock_tests.blood"),
        ]
        for package, dest in (("inspection", "inspection"), ("recording", "recording"),
                              ("studio/session", "workbench")):
            blank.extend((f"{package}/{p.name}", f"vendor/{dest}/{p.name}")
                         for p in (root / package).glob("*.blood") if not p.name.endswith("_tests.blood"))
        self.assertCountEqual([tuple(line.split()) for line in (HERE / "blank.txt").read_text().splitlines()],
                              blank)

        # A Studio project takes the shared tools unchanged. Its registry and
        # package files name the game, so they live with the sample. Leave
        # out the adapters for the built-in games and the scene builder.
        studio = [pair for pair in blank if not pair[0].startswith("scaffold/")]
        swap = {"registry.blood", "package.blood", "games.blood", "harbour.blood", "levels.blood", "pond.blood", "forest.blood"}
        studio.extend((f"studio/projects/{p.name}", f"vendor/projects/{p.name}")
                      for p in (root / "studio/projects").glob("*.blood")
                      if p.name not in swap and not p.name.endswith("_tests.blood"))
        studio.extend((f"tools/{name}.blood", f"vendor/wake/{name}.blood")
                      for name in ("studio", "studio_export", "suite"))
        studio.extend((f"profiles/{name}.blood", f"vendor/profiles/{name}.blood")
                      for name in ("kit", "manifest", "pack", "project"))
        studio.append(("profiles/cli/commands.blood", "vendor/parcel/commands.blood"))
        moved = {"registry.blood": "vendor/projects/registry.blood", "wake.blood": "vendor/wake/main.blood",
                 "parcel.blood": "vendor/parcel/main.blood", "projects.in": "vendor/projects/package.blood",
                 "workspace.in": "workspace.blood"}
        moved |= {f"{name}.in": f"vendor/{name}/package.blood" for name in ("wake", "parcel", "profiles")}
        moved |= {f"{name}.in": f"{name}/package.blood" for name in ("game", "player", "play")}
        checks = {"check.sh", "studio_test.mjs", "browser_test.py"}
        for source in (HERE / "sled").rglob("*"):
            name = source.relative_to(HERE / "sled").as_posix()
            if source.is_file() and name not in checks:
                studio.append((f"scaffold/sled/{name}", moved.get(name, name)))
        self.assertCountEqual([tuple(line.split()) for line in (HERE / "studio.txt").read_text().splitlines()],
                              studio)

        common = dict(line.split() for line in (HERE / "commands.txt").read_text().splitlines())
        self.assertEqual(common.get("scaffold/assets.blood"), "cli/assets.blood")
        for package in ("tidewatch", "logbook"):
            for source in (root / package).glob("*.blood"):
                if not source.name.endswith("_tests.blood"):
                    name = source.relative_to(root).as_posix()
                    self.assertEqual(common.get(name), name)

        profile = dict(line.split() for line in (HERE / PROFILE).read_text().splitlines())
        self.assertIn("workspace.blood", profile.values())
        self.assertIn("cli/package.blood", profile.values())
        if TWO_D:
            for dest in (*common.values(), *profile.values()):
                self.assertFalse(dest.startswith("glb/"), dest)
            return

        skyhook = [
            ("LICENSE", "vendor/LICENSE"),
            ("starter/.gitignore", ".gitignore"),
            ("scaffold/skyhook.in", "workspace.blood"),
            ("scaffold/skyhook.md", "README.md"),
            ("experiments/skyhook/blood-lint.json", "blood-lint.json"),
        ]
        for package in ("controller3d", "scene3d", "stage3d"):
            skyhook.extend((f"{package}/{p.name}", f"vendor/{package}/{p.name}")
                           for p in (root / package).glob("*.blood") if not p.name.endswith("_tests.blood"))
        for folder, dest in (("experiments/skyhook", "game"), ("experiments/skyhook/headless", "headless")):
            skyhook.extend((f"{folder}/{p.name}", f"{dest}/{p.name}") for p in (root / folder).glob("*.blood"))
        self.assertCountEqual([tuple(line.split()) for line in (HERE / "skyhook.txt").read_text().splitlines()],
                              skyhook)

        for source in (root / "experiments/assets3d/importer").glob("*.blood"):
            if source.name.endswith("_tests.blood"):
                continue
            name = source.relative_to(root).as_posix()
            if source.name == "package.blood":
                name = "scaffold/asset_glb.in"
            self.assertEqual(profile.get(name), "glb/" + source.name)


class Scaffold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        builder = Path(tmp.name).resolve() / ("builder.exe" if os.name == "nt" else "builder")
        subprocess.run(["blood", "build", "scaffoldbuild.main", "--release", "-o", builder],
                       cwd=HERE.parent, env={**os.environ, "BLOOD_OFFLINE": "1"}, check=True, timeout=180)
        cls.builder = [builder, "--2d"] if TWO_D else [builder]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name)

    def test_generated_source(self):
        reference = runpy.run_path(str(HERE / "reference.py"))
        expected = reference["generate"](TWO_D).encode("utf-8")
        actual = subprocess.check_output([*self.builder, "--source"], cwd=HERE.parent,
                                         env={**os.environ, "PATH": ""}, timeout=30)
        self.assertEqual(actual, expected)

    def test_invalid_manifest_preserves_binary(self):
        folder = self.cwd / "scaffold"
        folder.mkdir()
        shutil.copy(HERE / "main.blood", folder)
        output = self.cwd / "framewake"
        output.write_bytes(b"old")
        (self.cwd / "file").write_bytes(b"data")
        (self.cwd / "binary").write_bytes(b"bad\xff")
        (self.cwd / "link").symlink_to("file")
        (self.cwd / "alias").symlink_to("scaffold", target_is_directory=True)

        # Detect compiler calls even if the builder handles a failed build.
        marker = self.cwd / "compiled"
        if os.name == "posix":
            compiler = self.cwd / "blood"
            compiler.write_text('#!/bin/sh\n> "$MARKER"\nexit 1\n')
            compiler.chmod(0o700)
        env = {**os.environ, "PATH": str(self.cwd), "MARKER": str(marker)}

        def reject(*args):
            result = subprocess.run([*self.builder, *args], cwd=self.cwd, env=env,
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(b"framewake build:", result.stderr)
            self.assertNotIn(b"source: scaffold/main.blood", result.stderr)
            self.assertFalse(marker.exists())
            self.assertEqual(output.read_bytes(), b"old")

        def invalid(name, manifest):
            with self.subTest(name=name, manifest=manifest):
                (folder / name).write_text(manifest, encoding="utf-8")
                reject(output)

        (folder / "files.txt").write_text("file vendor/engine/game")
        for name in TEMPLATES:
            (folder / name).write_text("file valid")
        (folder / "commands.txt").write_text(COMMON_COMMANDS)
        (folder / PROFILE).write_text(PROFILE_COMMANDS)
        subprocess.run([*self.builder, "--source"], cwd=self.cwd, env=env,
                       stdout=subprocess.DEVNULL, check=True, timeout=10)
        self.assertFalse(marker.exists())
        if os.name == "posix":
            # Prove that valid inventories reach the compiler. A missing
            # dependency must not make every rejection appear to pass.
            result = subprocess.run([*self.builder, output], cwd=self.cwd, env=env,
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(b"blood build failed", result.stderr)
            self.assertTrue(marker.exists())
            marker.unlink()
            reject(b"bad\xff")
            reject(b"--verify\xff", output)
            dangling = self.cwd / "dangling"
            dangling.symlink_to("absent")
            reject("missing-parent/../dangling")
            self.assertTrue(dangling.is_symlink())
            self.assertFalse((self.cwd / "absent").exists())
            reject("link")
            self.assertTrue((self.cwd / "link").is_symlink())
        reject("scaffold")
        (folder / "files.txt").write_bytes(b"file game\xff")
        reject(output)
        for manifest in (
            "", "file", "file game extra", "missing game", "binary game", "link game",
            "alias/files.txt game", "scaffold game", "file con.txt", "file a/LpT1",
            "file game.", "file a:b", "file 夜", "file A/b\nfile a/c",
            "../file game", "file ../game", "file /game", "file a\\b", "file a//b",
            "file a\nfile a", "file A\nfile a", "file a\nfile a/b", "file a/b\nfile a",
        ):
            invalid("files.txt", manifest)
        (folder / "files.txt").write_text("file vendor/engine/game")
        for manifest in ("", "file ../game", "file vendor/engine/game", "file Vendor/engine/new"):
            invalid("windpost.txt", manifest)
        (folder / "windpost.txt").write_text("file valid")
        for name in TEMPLATES[1:]:
            invalid(name, "file vendor/engine/game")
            (folder / name).write_text("file valid")
        if not TWO_D:
            (folder / "skyhook.txt").unlink()
            reject(output)
            invalid("skyhook.txt", "missing game")
            (folder / "skyhook.txt").write_text("file valid")
        for name, valid in (("commands.txt", COMMON_COMMANDS), (PROFILE, PROFILE_COMMANDS)):
            (folder / name).unlink()
            reject(output)
            for manifest in ("", "link cli/alias.blood", "file cli/main.blood",
                             "file CLI/main_tests.blood", "file ../outside"):
                invalid(name, manifest)
            (folder / name).write_text(valid)
        invalid(PROFILE, PROFILE_COMMANDS + "file cli/assets.blood")
        self.assertFalse(list(self.cwd.glob(".framewake.blood-tmp-*")))

    @unittest.skipUnless(os.name == "posix", "uses a POSIX compiler stub")
    def test_failed_compiler_keeps_output(self):
        folder = self.cwd / "scaffold"
        folder.mkdir()
        for name in ("main.blood", "main_tests.blood"):
            shutil.copy(HERE / name, folder)
        for name in ("files.txt", *TEMPLATES):
            (folder / name).write_text("file game\n")
        (folder / "commands.txt").write_text(COMMON_COMMANDS)
        (folder / PROFILE).write_text(PROFILE_COMMANDS)
        (self.cwd / "file").write_bytes(b"template")
        sdk = self.cwd / "sdk"
        (sdk / "v1").mkdir(parents=True)
        (self.cwd / "current").symlink_to("sdk/v1")
        compiler = sdk / "blood"
        compiler.write_text("""#!/bin/sh
set -eu
test "$BLOOD_OFFLINE" = 1
test -f cli/main.blood
test -f cli/assets.blood
test -f cli/package.blood
test -f workspace.blood
test "$XDG_CACHE_HOME" = "${PWD%/*}/cache"
printf '%s\\n' "$1" >> "$MARKER"
if [ "$1" = build ]; then
    printf incomplete > "$5"
    exit 1
fi
""")
        compiler.chmod(0o700)
        marker = self.cwd / "calls"
        env = {**os.environ, "PATH": "current/..", "BLOOD_OFFLINE": "0", "MARKER": str(marker)}
        dest = self.cwd / "my tools"
        dest.mkdir()
        output = dest / "framewake"
        output.write_bytes(b"previous")
        result = subprocess.run([*self.builder, "my tools/framewake", "--verify"],
                                cwd=self.cwd, env=env, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"blood build failed", result.stderr)
        self.assertEqual(marker.read_text().splitlines(), ["check", "lint", "test", "test", "test", "build"])
        self.assertEqual(output.read_bytes(), b"previous")
        self.assertEqual(list(dest.iterdir()), [output])

        # Empty POSIX search entries select the caller's working directory.
        (self.cwd / "blood").symlink_to(compiler)
        for directory, interpreter in (("stale", "/does-not-exist/framewake-test"),
                                       ("notdir", "/dev/null/python")):
            script = self.cwd / directory / "blood"
            script.parent.mkdir()
            script.write_text(f"#!{interpreter}\n")
            script.chmod(0o700)
        for search in (":missing", "missing::absent", "missing:", "", "stale:notdir:.:current/.."):
            with self.subTest(search=search):
                marker.unlink(missing_ok=True)
                result = subprocess.run([*self.builder, output], cwd=self.cwd,
                                        env={**env, "PATH": search}, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(b"blood build failed", result.stderr)
                self.assertEqual(marker.read_text().splitlines(), ["build"])
                self.assertEqual(output.read_bytes(), b"previous")
                self.assertEqual(list(dest.iterdir()), [output])

    @unittest.skipIf(TWO_D, "the compatibility launcher builds the full CLI")
    def test_compatibility_launcher(self):
        output = Path("tools here") / ("framewake.exe" if os.name == "nt" else "framewake")
        if os.name == "posix":
            compiler = self.cwd / "blood"
            compiler.write_text("""#!/bin/sh
set -eu
test "$BLOOD_OFFLINE" = 1
printf '%s\\n' "$@"
""")
            compiler.chmod(0o700)
            command = [sys.executable, "-IB", HERE / "build.py", output, "--verify"]
            args = subprocess.check_output(command, cwd=self.cwd, timeout=10,
                                           env={**os.environ, "PATH": ".", "BLOOD_OFFLINE": "0"})
            self.assertEqual(args.decode().splitlines(), ["run", "scaffoldbuild.main", "--release",
                                                          "--", "--verify", str(self.cwd / output)])
        subprocess.run([sys.executable, "-IB", HERE / "build.py", output], cwd=self.cwd,
                       env={**os.environ, "BLOOD_OFFLINE": "0"}, check=True, timeout=360)
        result = subprocess.check_output([self.cwd / output, "--help"], cwd=self.cwd,
                                         env={**os.environ, "PATH": ""}, timeout=10)
        self.assertIn(b"framewake new DEST", result)

    def test_cli(self):
        binary = self.cwd / ("framewake.exe" if os.name == "nt" else "framewake")
        subprocess.run([*self.builder, "--verify", binary], cwd=HERE.parent,
                       check=True, timeout=360)
        run_dir = self.cwd / "elsewhere"
        run_dir.mkdir()

        def cli(*args, ok=False):
            result = subprocess.run([binary, *args], cwd=run_dir, capture_output=True,
                                    env={**os.environ, "PATH": ""}, timeout=10)
            self.assertEqual(result.returncode, 0 if ok else 1, result.stderr)
            if ok:
                return result.stdout
            self.assertTrue(result.stderr)
            self.assertFalse(result.stdout)

        for args in (("--help",), ("new", "--help")):
            usage = cli(*args, ok=True)
            self.assertIn(b"framewake new DEST", usage)
            if TWO_D:
                self.assertIn(b"--template firefly|windpost|minimal|blank|studio]", usage)
                self.assertNotIn(b"skyhook", usage.lower())
                self.assertNotIn(b"glb", usage.lower())
            else:
                self.assertIn(b"--template firefly|windpost|minimal|blank|studio|skyhook", usage)
        if TWO_D:
            self.assertNotIn(b"glb", cli("assets", "--help", ok=True).lower())
            cli("new", "excluded", "--template", "skyhook")
            cli("assets", "glb", "--help")
            cli("assets", "glb", "build", "source.glb", "excluded.pack")
        for args in ((), ("bad", "dest"), ("new",), ("new", ""), ("new", "a", "b"),
                     ("new", "missing/child"), ("new", "--unknown"),
                     ("new", "a", "--template"), ("new", "a", "--template", "unknown"),
                     ("new", "a", "--other", "windpost"), ("new", "a", "--template", "windpost", "extra"),
                     ("new", "--help", "--template", "windpost"), ("new", "", "--template", "windpost"),
                     ("new", "missing/child", "--template", "windpost"),
                     ("new", "-a", "--template", "minimal"), ("new", "a", "--template", "minimal", "extra")):
            cli(*args)
        if os.name == "posix":
            cli("new", b"bad\xff")
            cli("new", "a", "--template", b"windpost\xff")
        self.assertEqual(list(run_dir.iterdir()), [])

        for profile, magic in (("windpost", b"WPAP"), ("tidewatch", b"TWAP")):
            pack = self.cwd / (profile + ".pack")
            data = cli("assets", profile, "pack", ok=True)
            self.assertEqual(data[:4], magic)
            pack.write_bytes(data)
            self.assertTrue(cli("assets", profile, "check", pack, ok=True).startswith(magic))

        empty = run_dir / "empty"
        empty.mkdir()
        file = run_dir / "file"
        file.write_bytes(b"keep")
        (run_dir / "link").symlink_to("empty", target_is_directory=True)
        (run_dir / "dangling").symlink_to("missing")
        for dest in ("file", "empty", "link", "dangling"):
            cli("new", dest)
            for template in ("windpost", "minimal", "blank", "studio", "skyhook"):
                cli("new", dest, "--template", template)
        self.assertEqual(file.read_bytes(), b"keep")
        self.assertEqual(list(empty.iterdir()), [])
        self.assertEqual(os.readlink(run_dir / "link"), "empty")
        self.assertEqual(os.readlink(run_dir / "dangling"), "missing")
        self.assertFalse((run_dir / "missing").exists())

        if sys.platform == "linux":
            import resource
            import signal

            # Fail on the last byte of session.blood. A fixed byte limit can
            # instead truncate an earlier source as the desktop host grows.
            desktop = HERE.parent / "desktop"
            session = (desktop / "session.blood").read_bytes()
            limit = len(session) - 1

            def limit_file_size():
                # Affect only the child. A partial write followed by EFBIG
                # must give recovery instructions and leave earlier files intact.
                signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
                resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

            result = subprocess.run([binary, "new", "partial", "--template", "windpost"],
                                    cwd=run_dir, capture_output=True, timeout=10,
                                    preexec_fn=limit_file_size)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertFalse(result.stdout)
            self.assertIn(b"failed to write partial/vendor/desktop/session.blood", result.stderr)
            self.assertIn(b"Inspect the incomplete project", result.stderr)
            partial = run_dir / "partial"
            files = {p: p.read_bytes() for p in partial.rglob("*") if p.is_file()}
            self.assertEqual(files, {
                partial / "vendor/desktop/host.blood": (desktop / "host.blood").read_bytes(),
                partial / "vendor/desktop/library.blood": (desktop / "library.blood").read_bytes(),
                partial / "vendor/desktop/package.blood": (desktop / "package.blood").read_bytes(),
                partial / "vendor/desktop/sdl.blood": (desktop / "sdl.blood").read_bytes(),
                partial / "vendor/desktop/session.blood": session[:limit],
            })
            cli("new", "partial", "--template", "windpost")
            self.assertEqual(files, {p: p.read_bytes() for p in partial.rglob("*") if p.is_file()})

        project = run_dir / "Firefly 夜"
        message = cli("new", project.name, ok=True)
        self.assertEqual(message, b"Created a Framewake project. Run these commands from the new directory.\n"
                                  b"  blood run headless.main --release\n  blood run play.main --release\n")
        if os.name == "posix":
            self.assertEqual(project.stat().st_mode & 0o077, 0)

        def inventory(name):
            return {dest: (HERE.parent / source).read_bytes()
                    for source, dest in (line.split() for line in (HERE / name).read_text().splitlines())}

        def check_files(folder, expected):
            actual = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()}
            self.assertEqual(actual.keys(), expected.keys())
            for path, data in expected.items():
                self.assertEqual(actual[path].read_bytes(), data, path)

        firefly = inventory("files.txt")
        check_files(project, firefly)
        self.assertEqual(cli("new", "explicit", "--template", "firefly", ok=True), message)
        check_files(run_dir / "explicit", firefly)
        firefly["README.md"] = b"local edit"
        (project / "README.md").write_bytes(firefly["README.md"])
        cli("new", project)
        cli("new", project, "--template", "windpost")
        check_files(project, firefly)

        wind = run_dir / "Windpost 夜"
        message = cli("new", wind.name, "--template", "windpost", ok=True)
        if os.name == "posix":
            self.assertEqual(wind.stat().st_mode & 0o077, 0)
        for name in ("post", "postplay"):
            self.assertIn(f"blood run {name}.main --release".encode(), message)
        vendor = {path: data for path, data in firefly.items()
                  if path.startswith(("vendor/engine/", "vendor/desktop/", "vendor/draw/", "vendor/sound/"))}
        expected = vendor | inventory("windpost.txt")
        check_files(wind, expected)
        cli("new", wind.name, "--template", "windpost")
        cli("new", wind.name)
        check_files(wind, expected)

        mote = run_dir / "Mote 夜"
        message = cli("new", mote.name, "--template", "minimal", ok=True)
        if os.name == "posix":
            self.assertEqual(mote.stat().st_mode & 0o077, 0)
        for name in ("demo", "moteplay"):
            self.assertIn(f"blood run {name}.main --release".encode(), message)
        expected = vendor | inventory("minimal.txt")
        check_files(mote, expected)
        cli("new", mote.name, "--template", "minimal")
        check_files(mote, expected)

        blank = run_dir / "Blank 夜"
        message = cli("new", blank.name, "--template", "blank", ok=True)
        self.assertIn(b"blood test --engine native", message)
        if os.name == "posix":
            self.assertEqual(blank.stat().st_mode & 0o077, 0)
        shared = {path: data for path, data in vendor.items() if path.startswith(("vendor/engine/", "vendor/draw/"))}
        expected = shared | inventory("blank.txt")
        check_files(blank, expected)
        cli("new", blank.name, "--template", "blank")
        check_files(blank, expected)
        self.verify_project(blank, "blank")

        sled = run_dir / "Sled 夜"
        message = cli("new", sled.name, "--template", "studio", ok=True)
        self.assertIn(b"blood build wake.main --release -o target/wake", message)
        if os.name == "posix":
            self.assertEqual(sled.stat().st_mode & 0o077, 0)
        expected = vendor | inventory("studio.txt")
        check_files(sled, expected)
        cli("new", sled.name, "--template", "studio")
        check_files(sled, expected)

        if not TWO_D:
            skyhook = run_dir / "Skyhook 夜"
            message = cli("new", skyhook.name, "--template", "skyhook", ok=True)
            self.assertIn(b"Created a Skyhook project.", message)
            self.assertIn(b"blood run skyhookcli.main --release", message)
            if os.name == "posix":
                self.assertEqual(skyhook.stat().st_mode & 0o077, 0)
            engine = {path: data for path, data in firefly.items() if path.startswith("vendor/engine/")}
            expected = engine | inventory("skyhook.txt")
            check_files(skyhook, expected)
            cli("new", skyhook.name, "--template", "skyhook")
            check_files(skyhook, expected)

            self.verify_project(skyhook, "skyhook")
        self.verify_project(mote, "minimal")
        self.verify_project(project, "firefly")
        self.verify_project(wind, "windpost")

    def verify_project(self, project, template):
        # Check the private copy. The compiler must resolve every dependency
        # here without reaching back into the checkout or a package registry.
        env = {**os.environ, "BLOOD_OFFLINE": "1", "BLOOD_NO_VERDICT_CACHE": "1",
               "XDG_CACHE_HOME": str(self.cwd / f"{template}-cache")}
        if template == "skyhook":
            self.verify_skyhook(project, env)
            return
        if template == "blank":
            for args in (["check"], ["lint"], ["test", "--engine", "native"]):
                subprocess.run(["blood", *args], cwd=project, env=env, timeout=180, check=True)
            return
        desktop = sys.platform == "linux" and platform.machine().lower() in ("x86_64", "amd64")
        # Only the Linux player links the native SDL host. Other machines
        # can still test their copy of the simulation, CLI and browser game.
        packages = []
        if not desktop:
            packages = ["framewake", "draw", "sound"]
            if template == "minimal":
                packages.extend(["mote", "motetape", "demo", "motescene", "motecontrols", "moteweb"])
            elif template == "windpost":
                packages.extend(["assets", "windpost", "post", "postscene", "postweb"])
            else:
                packages.extend(["game", "headless", "scene", "firefly_web"])
        # Package targets also select tests of dependent players in Blood
        # 0.0.25. Filter by the test namespace to exclude the Linux host.
        native = ["test", "--engine", "native"]
        for package in packages:
            native.extend(["-k", package + "."])
        for args in (["check", *packages], ["lint", *packages], native,
                     [*native, "--release"], [*native, "--release", "--guard"]):
            subprocess.run(["blood", *args], cwd=project, env=env, timeout=180, check=True)
        (project / "target").mkdir(exist_ok=True)
        if template == "minimal":
            # Compare both builds before the exercise changes the demo.
            self.verify_web(project, env, template)
            self.verify_mote(project, env, desktop)
            return
        entry = "post" if template == "windpost" else "headless"
        report = subprocess.check_output(
            ["blood", "run", entry + ".main", "--release"], cwd=project, env=env, timeout=180)
        if template == "windpost":
            self.assertIn(b"First difference at boundary 47:", report)
            self.assertIn(b"Status.Delivered at boundary 583, stamps 6/6", report)
            programs = [("post", "post")]
            if desktop:
                programs.append(("postplay", "windpost-player"))
            for entry, name in programs:
                subprocess.run(["blood", "build", entry + ".main", "--release", "-o", "target/" + name],
                               cwd=project, env=env, timeout=180, check=True)
                help_text = subprocess.check_output([project / "target" / name, "--help"],
                                                    cwd=project, env=env, timeout=10)
                self.assertTrue(help_text.startswith(f"usage: {name}".encode()))
        else:
            self.assertIn(b"First difference at tick 91.", report)
            self.assertIn(b"Status.Won, score 12/12", report)
            if os.name == "posix":
                self.verify_retry(project, env)

        self.verify_web(project, env, template)

    def verify_skyhook(self, project, env):
        for args in (["check"], ["lint"], ["test", "skyhook", "--engine", "native", "--release"]):
            subprocess.run(["blood", *args], cwd=project, env=env, timeout=180, check=True)

        demo = ["blood", "run", "skyhookcli.main", "--release"]
        report = subprocess.check_output(demo, cwd=project, env=env, timeout=180)
        self.assertIn(b"Trial (grace=4) docked at 351.", report)
        self.assertIn(b"First actor change at 262. First position change at 266.", report)

        shift = [*demo, "--", "--shift-lift"]
        moved = subprocess.check_output([*shift, "261", "5", "266"], cwd=project, env=env, timeout=180)
        self.assertIn(b"Trial (grace=3) docked at 351.", moved)
        self.assertIn(b"First lift change at 262.", moved)
        self.assertIn(b"Trial left platform 11 on input 262.", moved)
        for output in (report, moved):
            self.assertIn(b"Original (grace=3) fell at 304.", output)
            self.assertIn(b"Discarded trial. Original is paused at 266.", output)

        # One input later the shifted lift intersects the rider.
        rejected = subprocess.run([*shift, "262", "5", "266"], cwd=project, env=env,
                                  capture_output=True, timeout=180)
        self.assertEqual(rejected.returncode, 1, rejected.stderr)
        self.assertFalse(rejected.stdout)
        self.assertIn(b"Usage: skyhook", rejected.stderr)

        # Move the initial lift exactly as in the generated guide.
        game = project / "game/game.blood"
        start = b"box(-54000, -9000, -42000, 54000, 0, 42000)"
        shifted = b"box(-52200, -9000, -42000, 55800, 0, 42000)"
        self.assertEqual(game.read_bytes().count(start), 1)
        game.write_bytes(game.read_bytes().replace(start, shifted))
        edited = subprocess.check_output(demo, cwd=project, env=env, timeout=180)
        self.assertIn(b"Left platform 11 on input 262.", edited)
        self.assertIn(b"Original (grace=3) docked at 351.", edited)

    def verify_web(self, project, env, template):
        if shutil.which("wasm-ld"):
            env["BLOOD_WASM_LD"] = shutil.which("wasm-ld")
            web = "windpost/web" if template == "windpost" else "web"
            package, name = {"windpost": ("postweb", "windpost"), "minimal": ("moteweb", "mote"),
                             "firefly": ("firefly_web", "firefly")}[template]
            build = ["blood", "build", package, "--target", "wasm32-unknown-unknown",
                     "--emit", "cdylib", "--release", "-o", f"target/{name}.wasm"]
            export = ["blood", "run", "webexport.main", "--", name]
            options = dict(cwd=project, env=env, timeout=180)
            subprocess.run(build, check=True, **options)
            subprocess.run(export, check=True, **options)
            page = project / f"target/{name}.html"
            original = page.read_bytes()
            self.assertIn(b"Blood 0.0.25", original)
            if template == "firefly":
                # A fresh build can agree with the source but break the browser bridge.
                bridge = project / "web/bridge.blood"
                source = bridge.read_bytes()
                try:
                    bridge.write_bytes(source.replace(b'@export("fly_watch")', b'@export("fly_other")'))
                    subprocess.run(build, check=True, **options)
                    failed = subprocess.run(export, stderr=subprocess.PIPE, **options)
                    self.assertNotEqual(failed.returncode, 0)
                    self.assertIn(b"Missing Wasm function: fly_watch", failed.stderr)
                    self.assertEqual(page.read_bytes(), original)
                finally:
                    bridge.write_bytes(source)
                    subprocess.run(build, check=True, **options)
            if not shutil.which("node"):
                return
            commands = [["build_test.mjs"]]
            if template == "minimal":
                commands.extend([["test.mjs"], ["parity.mjs"]])
            elif template == "windpost":
                commands.extend([["test.mjs"], ["parity.mjs", "target/post"]])
            else:
                # Keep the standalone PCM script under this project's workspace.
                # An outer Blood checkout in TMPDIR can otherwise claim the
                # script and reject our disposable cache as an in-tree path.
                target = str(project / "target")
                env = {**env, "TMPDIR": target, "TEMP": target, "TMP": target}
                commands.append(["test.mjs", "--native-sound"])
                commands.append(["evidence_test.mjs", "target/firefly.wasm",
                                 *(["target/trial.json"] if os.name == "posix" else [])])
            for script, *args in commands:
                subprocess.run(["node", f"{web}/{script}", *args], cwd=project, env=env,
                               timeout=200 if script in ("parity.mjs", "build_test.mjs") else 60, check=True)

    def verify_mote(self, project, env, desktop):
        demo = ["blood", "run", "demo.main", "--release"]

        def evidence(*args):
            return subprocess.check_output([*demo, "--", *args], cwd=project, env=env, timeout=180)

        report = b"All lamps lit at tick 124. Replay from tick 120 matched the final state.\n"
        self.assertEqual(subprocess.check_output(demo, cwd=project, env=env, timeout=180), report)
        saved = project / "target/original.mote"
        recording = evidence("--record")
        saved.write_bytes(recording)
        self.assertTrue(json.loads(evidence("--compare", saved))["equal"])
        rules = json.loads(evidence("--rules", saved))
        self.assertTrue(rules["equal"])
        self.assertEqual(rules["recorded"], rules["current"])
        self.assertEqual(rules["recorded"]["lamps"][2], {"x": 280, "y": 48})
        original_step = json.loads(evidence("--explain", saved, "124"))
        self.assertEqual(original_step["step"]["lamps"][2], {
            "id": 2, "centre": {"x": 280, "y": 48}, "distance_squared": 64,
            "threshold_squared": 64, "lit_this_step": True,
        })
        self.assertEqual(evidence("--retry", saved, "123", "right"), recording)
        later = project / "target/later.mote"
        later.write_bytes(evidence("--retry", saved, "123", "still", "right"))
        self.assertEqual(json.loads(evidence("--compare", later))["replay_end"], 125)
        gap = {"first": 124, "last": 124, "rejoin": None}
        self.assertEqual(json.loads(evidence("--next-gap", saved, later, "123")), {
            "from": 123, "common_through": 124, "position": gap, "state": gap,
        })
        broken = project / "target/truncated.mote"
        broken.write_bytes(recording[:-1])
        result = subprocess.run([*demo, "--", "--compare", broken], cwd=project, env=env,
                                timeout=180, capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"invalid .mote recording", result.stderr)
        self.assertFalse(result.stdout)

        rule = project / "game/game.blood"
        original = rule.read_bytes()
        if shutil.which("wasm-ld") and shutil.which("node"):
            # A custom project can place its fourth lantern outside the
            # original 320 by 180 artwork. B must never leave a ghost in A.
            # At 512 by 262 the original 125 frames fit in 64 MiB. The
            # extra moved frame requires its own allowance.
            course = original.replace(b"WIDTH: i32 = 320", b"WIDTH: i32 = 512")
            course = course.replace(b"HEIGHT: i32 = 180", b"HEIGHT: i32 = 262")
            # Co-locate lanterns 4 through 54 with the first one. Bit 53
            # plus bit 0 would round if the JSON reader used a JS Number.
            course = course.replace(b"LAMPS: u64 = 3", b"LAMPS: u64 = 54")
            course = course.replace(b"_ => .None", b"_ => .Some(framewake.Vec2 { x: 80, y: 76 })", 1)
            rule.write_bytes(course)
            subprocess.run(["blood", "build", "moteweb", "--target", "wasm32-unknown-unknown",
                            "--emit", "cdylib", "--release", "-o", "target/mote.wasm"],
                           cwd=project, env=env, timeout=180, check=True)
            subprocess.run(["node", "--input-type=module", "-"], cwd=project, env=env, check=True,
                           timeout=30, text=True, input="""
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createMote} from "./web/engine.mjs"
const game = await createMote(readFileSync("target/mote.wasm"))
assert.equal(game.lampCount, 54)
game.advance(17)
game.open(game.save())
game.openLampTrial(3, 24, 132)
assert.equal(game.pairAt(1).right.state.lit, 8)
game.openLampTrial(3, 360, 195)
const a = game.pairPixels("left", 0).slice()
assert.notDeepEqual(game.pairPixels("right", 0), a)
assert.deepEqual(game.pairPixels("left", 0), a)
""")
            subprocess.run(["node", "web/parity.mjs"], cwd=project, env=env, timeout=200, check=True)
            rule.write_bytes(original)
        # Custom games can change the predicate without changing the radius.
        strict = original.replace(b"distance <= threshold", b"distance < threshold")
        self.assertNotEqual(strict, original)
        rule.write_bytes(strict)
        exact = json.loads(evidence("--explain-lamp", saved, "2", "279", "48", "124"))
        self.assertEqual(exact["left"]["distance_squared"], exact["left"]["threshold_squared"])
        self.assertFalse(exact["left"]["lit_this_step"])
        self.assertTrue(exact["right"]["lit_this_step"])
        # If an edited rule moves again after checking the lanterns, use
        # the position and threshold from the check, not the final state.
        shifted = original.replace(b"s.tick += 1", b"s.position.x += 1\n    s.tick += 1")
        rule.write_bytes(shifted.replace(b"8*8", b"80*80"))
        changed = json.loads(evidence("--explain", saved, "1"))
        self.assertEqual(changed["replay"]["x"], 27)
        shifted_rules = json.loads(evidence("--rules", saved))
        self.assertEqual(shifted_rules["recorded"], rules["recorded"])
        self.assertEqual(shifted_rules["current"], {**rules["current"], "threshold_squared": 6400})
        self.assertFalse(shifted_rules["equal"])
        self.assertEqual(changed["step"]["lamps"][0], {
            "id": 0, "centre": {"x": 80, "y": 76}, "position": {"x": 26, "y": 130},
            "distance_squared": 5832, "threshold_squared": 6400, "lit_this_step": True,
        })
        trial = json.loads(evidence("--explain-lamp", saved, "0", "26", "130", "1"))
        self.assertEqual(trial["left"]["distance_squared"], 5832)
        self.assertEqual(trial["right"]["distance_squared"], 0)
        for side in ("left", "right"):
            self.assertEqual(trial[side]["position"], {"x": 26, "y": 130})
            self.assertEqual(trial[side]["threshold_squared"], 6400)
            self.assertTrue(trial[side]["lit_this_step"])
        if desktop and supports_sdl():
            # Start one tick to the left, then reverse. This needs two more
            # ticks to reach the same lamp and exercises all four SDL keys.
            turn = original.replace(b"right: tick < DEMO_TICKS", b"left: tick == 0, right: tick > 0")
            self.assertNotEqual(turn, original)
            rule.write_bytes(turn.replace(b"DEMO_TICKS: u64 = 124", b"DEMO_TICKS: u64 = 126"))
            smoke = ["blood", "run", "moteplay.main", "--release", "--", "--smoke"]
            dummy = {**env, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}
            output = subprocess.check_output(smoke, cwd=project, env=dummy, timeout=180)
            self.assertEqual(output, b"All lamps lit at tick 126.\n")
            played = subprocess.check_output([*smoke, "--record"], cwd=project, env=dummy, timeout=180)
            self.assertEqual(played, evidence("--record"))

        # Follow the README exercise in the generated copy.
        moved = original.replace(b"x: 280", b"x: 284")
        rule.write_bytes(moved)
        result = subprocess.run(demo, cwd=project, env=env, timeout=180, capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertFalse(result.stdout)
        won = {"tick": 124, "x": 272, "y": 48, "lit": 7, "won": True}
        missed = {**won, "lit": 3, "won": False}
        lamps = [*rules["current"]["lamps"][:2], {"x": 284, "y": 48}]
        self.assertEqual(json.loads(evidence("--rules", saved)), {
            "equal": False, "recorded": rules["recorded"], "current": {**rules["current"], "lamps": lamps},
        })
        comparison = json.loads(evidence("--compare", saved))
        self.assertEqual(comparison, {
            "equal": False, "original_end": 124, "replay_end": 124,
            "original": won, "replay": missed, "compared_from": 0, "compared_through": 124,
            "unmatched_original": 0, "unmatched_replay": 0,
            "first": 124, "field": "lit", "last": 124, "count": 1,
        })
        before = json.loads(evidence("--inspect", saved, "123"))
        self.assertEqual(before["original"], before["replay"])
        self.assertEqual(before["input"], {"left": False, "right": True, "up": False, "down": False})
        self.assertEqual(before["replay_input"], before["input"])
        self.assertEqual(json.loads(evidence("--inspect", saved, "124")), {
            "boundary": 124, "original": won, "replay": missed, "input": None, "replay_input": None,
        })
        explained = json.loads(evidence("--explain", saved, "124"))
        self.assertEqual(explained["original"], original_step["original"])
        self.assertNotIn("won", explained["original"])
        self.assertEqual(explained["input"], before["input"])
        self.assertEqual(explained["replay_before"], before["replay"])
        self.assertEqual(explained["replay"], missed)
        self.assertEqual(explained["step"]["lamps"][2], {
            "id": 2, "centre": {"x": 284, "y": 48}, "distance_squared": 144,
            "threshold_squared": 64, "lit_this_step": False,
        })

        rule.write_bytes(moved.replace(b"DEMO_TICKS: u64 = 124", b"DEMO_TICKS: u64 = 126"))
        self.assertEqual(subprocess.check_output(demo, cwd=project, env=env, timeout=180),
                         report.replace(b"124", b"126"))
        # Extending the demo must not add two inputs to the saved run.
        self.assertEqual(json.loads(evidence("--compare", saved)), comparison)
        extended_demo = evidence("--record")
        self.assertEqual(evidence("--retry", saved, "124", "right", "right"), extended_demo)
        if desktop and supports_sdl():
            # A resumed input sequence gets its own 17, 17, 16 ms phase.
            for at in ("121", "122", "124"):
                resume = ["blood", "run", "moteplay.main", "--release", "--",
                          "--resume", saved, at, "--smoke", "--record"]
                self.assertEqual(subprocess.check_output(resume, cwd=project, env=dummy, timeout=180), extended_demo)
        if shutil.which("wasm-ld") and shutil.which("node"):
            subprocess.run(["blood", "build", "moteweb", "--target", "wasm32-unknown-unknown",
                            "--emit", "cdylib", "--release", "-o", "target/mote.wasm"],
                           cwd=project, env=env, timeout=180, check=True)
            subprocess.run(["node", "web/parity.mjs", saved], cwd=project, env=env,
                           timeout=200, check=True)
        self.assertEqual(saved.read_bytes(), recording)
        test = project / "headless/main_tests.blood"
        test.write_bytes(test.read_bytes().replace(b"124", b"126").replace(b"x: 272", b"x: 276"))
        subprocess.run(["blood", "test", "--engine", "native", "-k", "demo."],
                       cwd=project, env=env, timeout=180, check=True)

        # A new rule can step past the first all-lit boundary. MOTR
        # cannot represent that replay. Reject it without aborting.
        extended = project / "target/extended.mote"
        longer = evidence("--record")
        extended.write_bytes(longer)
        rule.write_bytes(original.replace(b"s.lit == (1u64 << LAMPS) - 1", b"s.tick >= 126"))
        result = subprocess.run([*demo, "--", "--compare", extended], cwd=project, env=env,
                                timeout=180, capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"cannot replay this recording in MOTR", result.stderr)
        self.assertFalse(result.stdout)
        # Boundary 125 violates MOTR. Reject it both as the incoming
        # step and as part of the prefix to the next boundary.
        for boundary in ("125", "126"):
            result = subprocess.run([*demo, "--", "--explain", extended, boundary], cwd=project,
                                    env=env, timeout=180, capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(b"cannot explain this boundary in MOTR", result.stderr)
            self.assertFalse(result.stdout)
        self.assertEqual(extended.read_bytes(), longer)

        # Neither host should wait for input or invent a first tick when
        # the demo ends at its starting boundary.
        if desktop and supports_sdl():
            for edited in (original.replace(b"DEMO_TICKS: u64 = 124", b"DEMO_TICKS: u64 = 0"),
                           original.replace(b"State { position:", b"State { lit: 7, position:")):
                rule.write_bytes(edited)
                empty = evidence("--record")
                self.assertEqual(len(empty), 81)
                played = subprocess.check_output([*smoke, "--record"], cwd=project, env=dummy, timeout=180)
                self.assertEqual(played, empty)

            # A rule that reports a successful step without advancing must
            # not make smoke select input zero forever or drop that input.
            broken = original.replace(b"let origin = s.position",
                                      b"if input.right { return true }\n    let origin = s.position")
            self.assertNotEqual(broken, original)
            rule.write_bytes(broken)
            subprocess.run(["blood", "build", "moteplay.main", "--release", "-o", "target/check-step"],
                           cwd=project, env=dummy, check=True, timeout=180)
            result = subprocess.run(["target/check-step", "--smoke", "--record"], cwd=project, env=dummy,
                                    timeout=10, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"one tick per demo input", result.stderr)
            self.assertFalse(result.stdout)

    def verify_retry(self, project, env):
        # A local edit to the candidate rule must never run in the baseline.
        rule = project / "game/rule.blood"
        original = rule.read_bytes()
        unfinished = b"namespace game\nfn retry_motion("
        command = [sys.executable, "-B", "retry.py"]
        trial = "target/trial.json"
        try:
            rule.write_bytes(unfinished)
            output = subprocess.check_output(
                [*command, "--save", trial, "assist.blood.example"], cwd=project, env=env, timeout=420)
            self.assertEqual(rule.read_bytes(), unfinished)
        finally:
            rule.write_bytes(original)
        saved = (project / trial).read_bytes()
        evidence = json.loads(saved)
        self.assertEqual(evidence["flight"], {"firefly": 1, "inputs": "." * 144})
        self.assertEqual(evidence["comparison"], {
            "first": 138, "last": 144, "field": "after.position.y", "left": 104, "right": 102,
            "differing": 7, "unmatched": 0})
        self.assertEqual(evidence["baseline"][-1]["status"], "lost")
        self.assertEqual(evidence["candidate"][-1]["status"], "playing")
        shown = subprocess.check_output([*command, "--show", trial], cwd=project,
                                        env={**env, "PATH": ""}, timeout=10)
        self.assertEqual(shown, output.replace(b"assist.blood.example", b"Candidate"))

        # An early loss must leave the rest of the original visible in the report.
        demo = subprocess.check_output(["blood", "run", "headless.main", "--release", "--", "--demo"],
                                       cwd=project, env=env, timeout=180)
        (project / "target/demo.json").write_bytes(demo)
        for speed in (0, 1):
            (project / f"target/rule{speed}.blood").write_text(
                "namespace game\nfn retry_motion(fly: Actor, input: Input, normal: i32) -> i32 "
                f"{{ {speed} }}\n", encoding="utf-8")
        rules = ["target/rule1.blood", "target/rule0.blood"]
        if sys.platform == "linux":
            # Put a valid rule on each side of the rejected one for the launcher comparison.
            rules.insert(0, "./assist.blood.example")
        batch = ["--fork", "0", "--flight", "target/demo.json", *rules]
        result = subprocess.run([*command, *batch], cwd=project, env=env, capture_output=True, timeout=840)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"invalid motion or failed tick 0", result.stderr)
        self.assertIn(b"won at boundary 1200, score 12", result.stdout)
        self.assertNotIn(b"rule1.blood", result.stdout)
        self.assertIn(b"lost at boundary 144, score 1", result.stdout)
        self.assertIn(b"1056 unmatched baseline", result.stdout)

        if sys.platform == "linux":
            retry = ["blood", "run", "retry.blood", "--"]
            launcher = [*retry, "--save"]
            report = subprocess.check_output(
                [*launcher, "target/native.json", "assist.blood.example"], cwd=project, env=env, timeout=420)
            self.assertEqual((project / "target/native.json").read_bytes(), saved)
            self.assertEqual(report, shown)
            self.assertEqual(rule.read_bytes(), original)

            occupied = subprocess.run([*launcher, "target/demo.json", "assist.blood.example"],
                                      cwd=project, env=env, capture_output=True, timeout=180)
            self.assertEqual(occupied.returncode, 1, occupied.stderr)
            self.assertIn(b"use a new output name", occupied.stderr)
            self.assertEqual((project / "target/demo.json").read_bytes(), demo)

            # A missing supplied recording must fail before either mode starts a build.
            tools = project / "target/preflight"
            tools.mkdir()
            compiler = tools / "blood"
            compiler.write_text('#!/bin/sh\n: > "$0.called"\nexit 1\n', encoding="utf-8")
            compiler.chmod(0o700)
            for args in ([], ["--save", "target/missing-trial.json"]):
                refused = subprocess.run(
                    [shutil.which("blood"), *retry[1:], *args, "--flight", "target/missing.json",
                     "assist.blood.example"], cwd=project, capture_output=True, timeout=180,
                    env={**env, "PATH": str(tools) + os.pathsep + env["PATH"]})
                self.assertEqual(refused.returncode, 1, refused.stderr)
                self.assertIn(b"target/missing.json", refused.stderr)
                self.assertFalse((tools / "blood.called").exists())
                self.assertFalse((project / "target/missing-trial.json").exists())

            failed = subprocess.run([*launcher, "target/invalid.json", "--fork", "0",
                                     "--flight", "target/demo.json", "target/rule1.blood"],
                                    cwd=project, env=env, capture_output=True, timeout=420)
            self.assertEqual(failed.returncode, 1, failed.stderr)
            self.assertIn(b"invalid motion or incomplete replay", failed.stderr)
            self.assertFalse((project / "target/invalid.json").exists())
            self.assertEqual((project / trial).read_bytes(), saved)

            try:
                rule.write_bytes(unfinished)
                default = subprocess.check_output(
                    [*retry, "assist.blood.example"], cwd=project, env=env, timeout=420)
                self.assertEqual(default, output)
                self.assertEqual(rule.read_bytes(), unfinished)
            finally:
                rule.write_bytes(original)

            self.assertIn(b"assist.blood.example:", result.stdout)
            self.assertIn(b"target/rule0.blood:", result.stdout)
            (project / "target/unfinished.blood").write_bytes(unfinished)
            mixed = subprocess.run([*retry, *batch[:-1], "target/unfinished.blood", batch[-1]],
                                   cwd=project, env=env, capture_output=True, timeout=840)
            self.assertEqual(mixed.returncode, 1, mixed.stderr)
            self.assertEqual(mixed.stdout, result.stdout)
            self.assertIn(b"target/rule1.blood", mixed.stderr)
            self.assertIn(b"target/unfinished.blood: failed", mixed.stderr)
            self.assertEqual(rule.read_bytes(), original)

            multiple = subprocess.run(
                [*launcher, "target/multiple.json", "assist.blood.example", "target/rule0.blood"],
                cwd=project, env=env, capture_output=True, timeout=180)
            self.assertNotEqual(multiple.returncode, 0, multiple.stderr)
            self.assertFalse((project / "target/multiple.json").exists())

        self.assertEqual((project / "target/demo.json").read_bytes(), demo)
        self.assertEqual(rule.read_bytes(), original)

        # Once the chosen rule has been compiled, move the executable
        # away from the sources and run it without build tools.
        def compiled(path):
            player = self.cwd / "test retry"
            try:
                rule.write_bytes((project / path).read_bytes())
                subprocess.run(["blood", "build", "headless.main", "--release", "-o", player],
                               cwd=project, env=env, check=True, timeout=180)
            finally:
                rule.write_bytes(original)
            return player

        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)

            def native(*args, error=False):
                result = subprocess.run([player, *args], cwd=work, env={"PATH": ""},
                                        capture_output=True, timeout=10)
                self.assertEqual(result.returncode, int(error), result.stderr)
                return result.stdout

            player = compiled("assist.blood.example")
            (work / "flight").write_bytes(native("--straight"))
            self.assertEqual(native("--record-retry", "flight", "137", "assist"), b"")
            self.assertEqual((work / "assist").read_bytes(), saved)
            self.assertEqual(native("--show", "assist"), shown)

            player = compiled("target/rule1.blood")
            (work / "demo").write_bytes(demo)
            self.assertEqual(native("--record-retry", "demo", "0", "invalid", error=True), b"")
            self.assertFalse((work / "invalid").exists())
            # A saved trial replays its recorded moves, even in a build
            # whose local rule cannot advance one tick.
            self.assertEqual(native("--show", "assist"), shown)

            player = compiled("target/rule0.blood")
            native("--record-retry", "demo", "0", "early")
            self.assertIn(b"1056 unmatched baseline", native("--show", "early"))
            reference = subprocess.check_output([*command, "--show", work / "early"],
                                                cwd=project, env={**env, "PATH": ""}, timeout=10)
            self.assertEqual(native("--show", "early"), reference)
            self.assertEqual((work / "demo").read_bytes(), demo)

            if sys.platform == "linux":
                # Exercise the checkout layout and a run where either default
                # (neutral inputs or fork 137) would change the evidence.
                checkout = work / "checkout.json"
                report = subprocess.check_output([
                    "blood", "run", "starter/retry.blood", "--", "--save", checkout,
                    "--flight", work / "demo", "--fork", "0", project / "target/rule0.blood",
                ], cwd=HERE.parent, env=env, timeout=420)
                self.assertEqual(checkout.read_bytes(), (work / "early").read_bytes())
                self.assertEqual(report, reference)
                self.assertEqual((work / "demo").read_bytes(), demo)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]] if TWO_D else None)
