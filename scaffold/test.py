"""Exercise the release binary away from its build tree."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class Scaffold(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name)

    def test_source_inventory(self):
        root = HERE.parent
        sources = dict(line.split() for line in (HERE / "files.txt").read_text().splitlines())
        self.assertEqual(sources.get("studio/bundle.mjs"), "vendor/studio/bundle.mjs")
        for package in ("engine", "desktop", "draw", "sound"):
            for source in (root / package).glob("*.blood"):
                if not source.name.endswith("_tests.blood"):
                    self.assertIn(source.relative_to(root).as_posix(), sources)
        for source in (root / "starter").glob("*/*"):
            if source.suffix in {".blood", ".html", ".css", ".mjs", ".py"}:
                self.assertIn(source.relative_to(root).as_posix(), sources)

    def test_invalid_manifest_preserves_binary(self):
        folder = self.cwd / "scaffold"
        folder.mkdir()
        shutil.copy(HERE / "build.py", folder)
        output = self.cwd / "framewake"
        output.write_bytes(b"old")
        (self.cwd / "file").write_bytes(b"data")
        (self.cwd / "link").symlink_to("file")
        (self.cwd / "alias").symlink_to("scaffold", target_is_directory=True)
        for manifest in (
            "", "missing game", "link game", "alias/build.py game", "scaffold game",
            "../file game", "file ../game", "file /game", "file a\\b", "file a//b",
            "file a\nfile a", "file A\nfile a", "file a\nfile a/b", "file a/b\nfile a",
        ):
            with self.subTest(manifest=manifest):
                (folder / "files.txt").write_text(manifest, encoding="utf-8")
                result = subprocess.run([sys.executable, "scaffold/build.py", output],
                                        cwd=self.cwd, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 1)
                self.assertIn(b"framewake build:", result.stderr)
                self.assertNotIn(b"main.blood", result.stderr)
                self.assertEqual(output.read_bytes(), b"old")

    def test_cli(self):
        binary = self.cwd / ("framewake.exe" if os.name == "nt" else "framewake")
        subprocess.run([sys.executable, HERE / "build.py", "--verify", binary],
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
            self.assertIn(b"framewake new DEST", cli(*args, ok=True))
        for args in ((), ("bad", "dest"), ("new",), ("new", ""), ("new", "a", "b"),
                     ("new", "missing/child"), ("new", "--unknown")):
            cli(*args)
        if os.name == "posix":
            cli("new", b"bad\xff")
        self.assertEqual(list(run_dir.iterdir()), [])

        empty = run_dir / "empty"
        empty.mkdir()
        file = run_dir / "file"
        file.write_bytes(b"keep")
        (run_dir / "link").symlink_to("empty", target_is_directory=True)
        (run_dir / "dangling").symlink_to("missing")
        for dest in ("file", "empty", "link", "dangling"):
            cli("new", dest)
        self.assertEqual(file.read_bytes(), b"keep")
        self.assertEqual(list(empty.iterdir()), [])
        self.assertEqual(os.readlink(run_dir / "link"), "empty")
        self.assertEqual(os.readlink(run_dir / "dangling"), "missing")
        self.assertFalse((run_dir / "missing").exists())

        project = run_dir / "Firefly 夜"
        message = cli("new", project.name, ok=True)
        for name in ("headless", "play"):
            self.assertIn(f"blood run {name}.main --release".encode(), message)
        if os.name == "posix":
            self.assertEqual(project.stat().st_mode & 0o077, 0)
        expected = {}
        for line in (HERE / "files.txt").read_text(encoding="utf-8").splitlines():
            source, dest = line.split()
            expected[project / dest] = (HERE.parent / source).read_bytes()

        def check_files():
            actual = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
            self.assertEqual(actual.keys(), expected.keys())
            for path, data in expected.items():
                self.assertEqual(actual[path], data, path)

        check_files()
        readme = project / "README.md"
        expected[readme] = b"local edit"
        readme.write_bytes(expected[readme])
        cli("new", project)
        check_files()

        # Check the private copy. The compiler must resolve every dependency
        # here without reaching back into the checkout or a package registry.
        env = {**os.environ, "BLOOD_OFFLINE": "1", "BLOOD_NO_VERDICT_CACHE": "1"}
        for args in (["check"], ["lint"], ["test", "--engine", "native"],
                     ["test", "--engine", "native", "--release", "--guard"]):
            subprocess.run(["blood", *args], cwd=project, env=env, timeout=180, check=True)
        report = subprocess.check_output(
            ["blood", "run", "headless.main", "--release"], cwd=project, env=env, timeout=180)
        self.assertIn(b"First difference at tick 91.", report)
        self.assertIn(b"Status.Won, score 12/12", report)

        if shutil.which("wasm-ld") and shutil.which("node"):
            env["BLOOD_WASM_LD"] = shutil.which("wasm-ld")
            (project / "target").mkdir(exist_ok=True)
            subprocess.run(["blood", "build", "firefly_web", "--target", "wasm32-unknown-unknown",
                            "--emit", "cdylib", "--release", "-o", "target/firefly.wasm"],
                           cwd=project, env=env, timeout=180, check=True)
            for command in ("build.mjs", "build_test.mjs"):
                subprocess.run(["node", "web/" + command], cwd=project, env=env, timeout=60, check=True)


if __name__ == "__main__":
    unittest.main()
