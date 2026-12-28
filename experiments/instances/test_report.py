"""Exercise both probe exits and saved sizes without timing another render."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


def samples(ns, **evidence):
    rows = "".join(json.dumps(dict(n=n, tick=t, draws=1 if (t+p)%2 else n,
                                   build_ns=ns, submit_ns=ns, through_read_ns=ns,
                                   gpu_ns=None, allocs=0, bytes=0, copies=0)) + "\n"
                   for n in (10, 1000, 10000) for t in range(2, 7) for p in range(2))
    return rows + json.dumps(dict(renderer="test GPU", format="RGB8, no MSAA", **evidence)) + "\n"


class Publication(unittest.TestCase):
    def test_interrupt_and_rebuild_preserve_previous_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("run.sh", "report.py"):
                shutil.copy(Path(__file__).with_name(name), root)
            target = root / "target"
            target.mkdir()
            for name in ("tiles.so", "instances.html", "tiles.wasm"):
                (target / name).write_bytes(b"old")
            native = target / "instances"
            native.write_text("#!/bin/sh\ncat native.log\n")
            native.chmod(0o755)
            (root / "native.log").write_text(samples(1, gl_version="3.3", peak_rss_kib=1024))
            (root / "web.log").write_text(samples(2, chrome_version="159", linear_bytes=65536))
            web = root / "web-test.cjs"
            web.write_text('process.stdout.write(require("fs").readFileSync("web.log"))')
            output = subprocess.check_output(["./run.sh"], cwd=root)
            saved = target / "measurement.json"
            original = saved.read_bytes()
            self.assertIn(b"instances.html 3\n", output)
            self.assertEqual(json.loads(original)["web"][0]["build_ns"], 2)

            evidence = json.loads(original)["evidence"]
            self.assertEqual(evidence["native"]["peak_rss_kib"], 1024)
            self.assertEqual(evidence["web"]["chrome_version"], "159")
            self.assertIn(b"test GPU", output)
            self.assertIn(b"65536", output)

            # SDL can consume TERM. The second signal must end the actual probe.
            script = native.read_text()
            native.write_text("#!/bin/sh\ntrap '' TERM\ntouch started\nexec sleep 8\n")
            failed = subprocess.run(["python3", "-c", "import report; report.measure('0.5s')"],
                                    cwd=root, capture_output=True, timeout=5)
            self.assertTrue((root / "started").exists())
            self.assertNotEqual(failed.returncode, 0)
            self.assertRegex(failed.stderr, b"SIGKILL|exit status 137")
            self.assertEqual(saved.read_bytes(), original)
            native.write_text(script)

            for extra in (dict(path="/private"), dict(gl_version="/private/driver")):
                invalid = dict(gl_version="3.3", peak_rss_kib=1024)
                invalid.update(extra)
                (root / "native.log").write_text(samples(1, **invalid))
                failed = subprocess.run(["./run.sh"], cwd=root, capture_output=True)
                self.assertNotEqual(failed.returncode, 0)
                self.assertEqual(saved.read_bytes(), original)

            (root / "native.log").write_text(samples(3, gl_version="4.6", peak_rss_kib=2048))
            (root / "web.log").write_text(samples(4).splitlines()[0])
            for script in ('process.kill(process.pid, "SIGTERM")', web.read_text()):
                web.write_text(script)
                failed = subprocess.run(["./run.sh"], cwd=root, capture_output=True)
                self.assertNotEqual(failed.returncode, 0)
                self.assertEqual(saved.read_bytes(), original)

            (target / "instances.html").write_bytes(b"rebuilt")
            self.assertEqual(subprocess.check_output(["python3", "report.py"], cwd=root), output)
            legacy = json.loads(original)
            del legacy["evidence"]
            saved.write_text(json.dumps(legacy))
            old = subprocess.check_output(["python3", "report.py"], cwd=root)
            self.assertEqual(old.count(b"evidence unavailable"), 2)


if __name__ == "__main__":
    unittest.main()
