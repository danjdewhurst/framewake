"""Run with python3 -B retry_tests.py. No compiler required."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import retry


def vector(y=0):
    return {"x": 0, "y": y}


def actor(y=104, kind="firefly"):
    return {"kind": kind, "position": vector(y), "size": {"x": 10, "y": 8}}


def report(inputs=".UDB", fork=1, loss=None):
    ticks = []
    for i, button in enumerate(inputs):
        tick = dict(result="ready", tick=i, boundary=i+1,
                    input=dict(up=button in "UB", down=button in "DB"),
                    before=actor(), after=actor(), requested=vector(), resolved=vector(),
                    score=0, status="playing", events=[])
        ticks.append(tick)
        if i+1 == loss:
            target = dict(index=2, actor=actor(110, "thorn"), motion=vector())
            tick.update(status="lost", events=[dict(kind=k, target=target) for k in ("contact", "loss")])
            break
    return dict(retry=1, course=1, flight=dict(firefly=1, inputs=inputs),
                fork=fork, end=len(ticks), ticks=ticks)


def encode(obj):
    return json.dumps(obj).encode()


class Reports(unittest.TestCase):
    def setUp(self):
        self.original = retry.validate(encode(report()), ".UDB", 1)

    def candidate(self, obj):
        return retry.validate(encode(obj), ".UDB", 1, self.original)

    def test_equal_and_rejoined(self):
        self.assertIn("0 differing", retry.compare(self.original, self.candidate(report())))
        obj = report()
        obj["ticks"][1].update(after=actor(102), requested=vector(-2), resolved=vector(-2))
        obj["ticks"][2].update(before=actor(102), requested=vector(2), resolved=vector(2))
        summary = retry.compare(self.original, self.candidate(obj))
        self.assertIn("2 differing", summary)
        self.assertIn("boundary 2 (after.position.y 104 -> 102), last at 3", summary)

    def test_impossible_motion(self):
        for x, dy in ((0, 3), (2, 0)):
            obj = report()
            move = {"x": x, "y": dy}
            after = actor(104 + dy)
            after["position"]["x"] = x
            obj["ticks"][-1].update(requested=move, resolved=move, after=after)
            with self.assertRaisesRegex(ValueError, "vertical motion"):
                self.candidate(obj)
        obj = report()
        obj["ticks"][-1]["requested"]["y"] = 2
        with self.assertRaisesRegex(ValueError, "vertical motion"):
            self.candidate(obj)
        obj = report(".", 0)
        obj["ticks"][0].update(before=actor(0), after=actor(-2),
                               requested=vector(-2), resolved=vector(-2))
        with self.assertRaisesRegex(ValueError, "offscreen"):
            retry.validate(encode(obj), ".", 0)

    def test_early_terminal(self):
        obj = report(loss=2)
        candidate = self.candidate(obj)
        self.assertIn("lost at boundary 2", retry.outcome(candidate))
        self.assertIn("1 differing, 2 unmatched baseline", retry.compare(self.original, candidate))
        with self.assertRaisesRegex(ValueError, "short baseline"):
            retry.validate(encode(obj), ".UDB", 1)
        obj["ticks"][-1].update(status="playing", events=[])
        with self.assertRaisesRegex(ValueError, "outcome"):
            self.candidate(obj)

    def test_finish_and_pickup(self):
        obj = report()
        target = dict(index=1, actor=actor(104, "light"), motion=vector())
        obj["ticks"][-1].update(score=1, status="won", events=[
            dict(kind="contact", target=target), dict(kind="pickup", target=target),
            dict(kind="win", target=None)])
        with patch.object(retry, "FINISH", 4):
            self.assertEqual(retry.outcome(self.candidate(obj)), "won at boundary 4, score 1")
            obj["ticks"][-1]["events"].pop()
            with self.assertRaisesRegex(ValueError, "outcome"):
                self.candidate(obj)

    def test_invalid_report(self):
        for key, value in (("course", 2), ("retry", True), ("fork", 0), ("end", 3),
                           ("flight", dict(firefly=1, inputs=".UD.")), ("ticks", [])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.candidate({**report(), key: value})
        for key, value in (("input", dict(up=1, down=False)), ("tick", 2), ("boundary", 1),
                           ("result", "overflow"), ("after", actor(103)), ("before", actor(102)),
                           ("score", False), ("status", "lost"), ("resolved", {}), ("events", [{}])):
            obj = report()
            obj["ticks"][1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.candidate(obj)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            retry.decode(b'{"retry":2,"retry":1}')

    def test_changed_prefix_and_start(self):
        obj = report()
        obj["ticks"][0].update(after=actor(106), requested=vector(2), resolved=vector(2))
        obj["ticks"][1].update(before=actor(106), requested=vector(-2), resolved=vector(-2))
        with self.assertRaisesRegex(ValueError, "pre-fork"):
            self.candidate(obj)
        obj = report(fork=0)
        obj["ticks"][0].update(before=actor(106), requested=vector(-2), resolved=vector(-2))
        with self.assertRaisesRegex(ValueError, "initial"):
            retry.validate(encode(obj), ".UDB", 0, self.original)

    def test_invalid_target_and_extra_ticks(self):
        obj = report(loss=4)
        del obj["ticks"][-1]["events"][0]["target"]["motion"]
        with self.assertRaises(ValueError):
            self.candidate(obj)
        obj = report()
        obj["ticks"][1] = report(loss=2)["ticks"][-1]
        with self.assertRaisesRegex(ValueError, "outcome"):
            self.candidate(obj)

    def test_light_can_only_be_collected_once(self):
        target = dict(index=1, actor=actor(104, "light"), motion=vector())
        pair = [dict(kind=k, target=target) for k in ("contact", "pickup")]
        for second in (1, 3):
            obj = report()
            for tick in (1, second):
                obj["ticks"][tick]["events"].extend(pair)
                for later in obj["ticks"][tick:]:
                    later["score"] += 1
            with self.subTest(second=second), self.assertRaisesRegex(ValueError, "repeated contact"):
                self.candidate(obj)


class Evidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "evidence.json"
        self.flight = self.root / "private-flight.json"
        self.flight.write_bytes(b' { "inputs": ".UDB", "firefly": 1 }\n')
        self.rule = self.root / "private-rule.blood"
        self.rule.write_bytes(b"private source")
        self.args = ["--flight", self.flight, "--fork", "1", "--save", self.path, self.rule]
        self.original = report()
        self.candidate = report(loss=2)

    def cli(self, *args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["retry.py", *map(str, args)]), \
                redirect_stdout(out), redirect_stderr(err):
            try:
                status = retry.main()
            except SystemExit as error:
                status = error.code
        self.assertEqual(status, expected, err.getvalue())
        self.assertEqual(bool(err.getvalue()), bool(expected))
        return out.getvalue()

    def launch(self, expected=0, build_error=None, replay_error=None):
        with patch.object(retry, "snapshot", return_value={}), \
                patch.object(retry, "build", side_effect=[None, build_error]), \
                patch.object(retry, "run", side_effect=[encode(self.original),
                                                       replay_error or encode(self.candidate)]):
            return self.cli(*self.args, expected=expected)

    def test_round_trip(self):
        summary = self.launch()
        obj = json.loads(self.path.read_bytes())
        self.assertEqual(obj, dict(evidence=1, course=1, flight=self.original["flight"], fork=1,
                                   baseline=self.original["ticks"], candidate=self.candidate["ticks"],
                                   comparison=dict(first=2, last=2, field="status", left="playing",
                                                   right="lost", differing=1, unmatched=2)))
        # Sorting keys would put events before status in this loss.
        self.path.write_text(json.dumps(obj, sort_keys=True))
        self.rule.unlink()
        self.flight.unlink()
        with patch.object(retry, "snapshot", side_effect=AssertionError), \
                patch.object(subprocess, "Popen", side_effect=AssertionError):
            self.assertEqual(self.cli("--show", self.path), summary.replace(str(self.rule), "Candidate"))

    def test_equal(self):
        self.candidate = report()
        self.launch()
        facts = json.loads(self.path.read_bytes())["comparison"]
        self.assertEqual(facts, dict(first=None, last=None, field=None, left=None, right=None,
                                     differing=0, unmatched=0))
        self.assertIn("0 differing", self.cli("--show", self.path))

    def test_invalid_evidence(self):
        self.launch()
        valid = self.path.read_bytes()
        for section, key, value in [
                ("", "evidence", True), ("", "course", 2), ("", "fork", -1),
                ("", "source", "unexpected"), ("", "candidate", {}), ("", "baseline", []),
                ("flight", "inputs", ".UD."), ("flight", "firefly", 2),
                ("comparison", "first", 2.0), ("comparison", "last", 3),
                ("comparison", "unmatched", 0), ("comparison", "differing", True),
                ("comparison", "field", "events.length"), ("comparison", "left", "won"),
                ("comparison", "right", None), ("comparison", "extra", 0),
                ("baseline", "boundary", 8), ("candidate", "requested", vector(2))]:
            obj = json.loads(valid)
            target = obj[section] if section else obj
            if isinstance(target, list):
                target = target[0]
            target[key] = value
            with self.subTest(section=section, key=key):
                self.path.write_bytes(encode(obj))
                self.assertEqual(self.cli("--show", self.path, expected=1), "")
        for data in (valid[:-5], b'{"course":1,' + valid[1:], b"[" * 2000, b"\xff"):
            self.path.write_bytes(data)
            self.assertEqual(self.cli("--show", self.path, expected=1), "")

    def test_modes(self):
        with patch.object(retry, "snapshot", side_effect=AssertionError):
            for args in ([], self.args[:-1], [*self.args, self.rule], ["--show", self.path, self.rule],
                         ["--show", self.path, "--fork", 137], ["--show", self.path, "--flight", self.flight],
                         ["--show", self.path, "--save", self.path]):
                self.cli(*args, expected=2)
        self.assertFalse(self.path.exists())

    def test_no_clobber(self):
        before = self.flight.read_bytes()
        for create in (lambda: self.path.write_bytes(before), self.path.mkdir,
                       lambda: self.path.symlink_to(self.flight),
                       lambda: self.path.symlink_to("missing"),
                       lambda: os.link(self.flight, self.path)):
            create()
            stat = self.path.lstat()
            self.launch(expected=1)
            self.assertEqual(self.path.lstat(), stat)
            self.assertEqual(self.flight.read_bytes(), before)
            if self.path.is_dir():
                self.path.rmdir()
            else:
                self.path.unlink()
            self.assertEqual(set(self.root.iterdir()), {self.flight, self.rule})

    def test_cleanup_failure_preserves_published_evidence(self):
        err = io.StringIO()
        with patch.object(retry.os, "unlink", side_effect=OSError("in use")), redirect_stderr(err):
            retry.save(self.path, ".UDB", 1, self.original["ticks"], self.candidate["ticks"])
        self.assertIn("could not remove temporary file", err.getvalue())
        self.assertIn("lost at boundary 2", self.cli("--show", self.path))

    def test_failed_summary_identifies_saved_result(self):
        err = io.StringIO()
        args = argparse.Namespace(fork=1, flight=self.flight, save=self.path, rules=[self.rule])
        with patch.object(retry, "snapshot", return_value={}), patch.object(retry, "build"), \
                patch.object(retry, "run", side_effect=[encode(self.original), encode(self.candidate)]), \
                patch.object(retry, "print_trial", side_effect=BrokenPipeError()), \
                redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(retry.retry(self.root, args), 1)
        self.assertIn(f"Saved {self.path}. Could not print", err.getvalue())
        self.assertIn("lost at boundary 2", self.cli("--show", self.path))

    def test_failures_leave_no_evidence(self):
        initial = set(self.root.iterdir())
        self.launch(expected=1, build_error=ValueError("compile error"))
        self.launch(expected=1, replay_error=subprocess.TimeoutExpired("retry", 10))
        self.launch(expected=1, replay_error=b"{}")
        for operation in ("fsync", "link"):
            with patch.object(retry.os, operation, side_effect=OSError("disk error")):
                self.launch(expected=1)
            self.assertEqual(set(self.root.iterdir()), initial)
        with patch.object(retry, "EVIDENCE_LIMIT", 10):
            self.launch(expected=1)
            self.assertEqual(set(self.root.iterdir()), initial)
        self.launch()
        with patch.object(retry, "EVIDENCE_LIMIT", self.path.stat().st_size - 1):
            with self.assertRaisesRegex(ValueError, "exceeds"):
                retry.show(self.path)


class Launcher(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        packages = ["vendor/engine", "vendor/draw", "vendor/sound", "game", "scene", "headless"]
        (self.root / "workspace.blood").write_text(
            'Workspace { toolchain: "0.0.25", members: ' + json.dumps(packages) + ' }')
        for package in packages:
            (self.root / package).mkdir(parents=True)
            (self.root / package / "package.blood").write_text(package)
        (self.root / retry.RULE).write_bytes(b"original")
        (self.root / "target").mkdir()
        (self.root / "target/retry").write_bytes(b"user build")

    def test_bounds_and_version(self):
        with self.assertRaises(ValueError):
            retry.read(self.root / retry.RULE, 2)
        with patch.object(retry, "run", return_value=b"blood 0.0.250"):
            with self.assertRaisesRegex(ValueError, "expected Blood"):
                retry.build(self.root, {})
        (self.root / "workspace.blood").write_text('Workspace { toolchain: "0.0.26" }')
        with self.assertRaisesRegex(ValueError, "pin Blood"):
            retry.snapshot(self.root)

    def test_private_cache_follows_workspace_on_success_and_failure(self):
        sentinel = self.root / "sentinel"
        sentinel.write_bytes(b"keep")
        script = """import os, sys
from pathlib import Path
cache = Path(os.environ["XDG_CACHE_HOME"])
cache.mkdir(exist_ok=True)
(cache / "sentinel").write_bytes(b"private")
sys.exit(int(sys.argv[1]))
"""
        with patch.dict(os.environ, XDG_CACHE_HOME=str(self.root)):
            for code in (0, 3):
                with self.subTest(code=code):
                    with retry.workspace() as folder:
                        args = (folder, sys.executable, "-c", script, str(code))
                        if code:
                            with self.assertRaisesRegex(ValueError, "exited 3"):
                                retry.run(*args)
                        else:
                            self.assertEqual(retry.run(*args), b"")
                        self.assertEqual((folder.parent / "cache/sentinel").read_bytes(), b"private")
                    self.assertFalse(folder.parent.exists())
                    self.assertEqual(sentinel.read_bytes(), b"keep")

    def test_process_limits(self):
        for script, error in (("import time; time.sleep(5)", subprocess.TimeoutExpired),
                              ("print('x'*5000)", ValueError),
                              ("import sys; sys.stderr.write('x'*5000)", ValueError),
                              ("import os; os.kill(os.getpid(), 9)", ValueError),
                              ("raise SystemExit(3)", ValueError)):
            with self.subTest(script=script), self.assertRaises(error):
                retry.run(self.root, sys.executable, "-c", script, timeout=0.5, limit=1024)

    def test_linked_workspace_member(self):
        folder = self.root / "scene"
        folder.rename(self.root / "saved")
        folder.symlink_to("scene", target_is_directory=True)
        with self.assertRaises((OSError, ValueError)):
            retry.snapshot(self.root)

    def test_setup_failure_stops_child_before_wait(self):
        with retry.selectors.DefaultSelector() as pipes, \
                patch.object(retry.selectors, "DefaultSelector", return_value=pipes), \
                patch.object(pipes, "register", side_effect=OSError("registration failed")), \
                patch.object(os, "killpg", wraps=os.killpg) as kill:
            with self.assertRaisesRegex(OSError, "registration failed"):
                retry.run(self.root, sys.executable, "-c", "import time; time.sleep(3)")
            kill.assert_called_once()

    def test_straight_default(self):
        inputs = "." * 144
        original = report(inputs, 137, loss=144)
        assisted = report(inputs, 137)
        y = 104
        for tick in assisted["ticks"][137:]:
            dy = -2 if y > 92 else 0
            tick.update(before=actor(y), after=actor(y + dy), requested=vector(dy), resolved=vector(dy))
            y += dy
        args = argparse.Namespace(fork=137, flight=None, save=None, rules=[self.root / retry.RULE])
        out = io.StringIO()
        with patch.object(retry, "build"), redirect_stdout(out), patch.object(
                retry, "run", side_effect=[encode(original["flight"]), encode(original), encode(assisted)]) as run:
            self.assertEqual(retry.retry(self.root, args), 0)
        self.assertEqual(run.call_args_list[0].args[1:], ("./retry", "--straight"))
        self.assertEqual(run.call_args_list[1].args[1:], ("./retry", "--baseline", "flight.json", "137"))
        self.assertEqual(run.call_args_list[2].args[1:], ("./retry", "--retry", "flight.json", "137"))
        self.assertIn("137 pre-fork traces matched", out.getvalue())
        self.assertIn("7 differing, 0 unmatched", out.getvalue())
        self.assertIn("boundary 138 (after.position.y 104 -> 102), last at 144", out.getvalue())

    def test_candidates_are_independent(self):
        seen = []
        recording = b' { "firefly": 1, "inputs": ".UDB" }\n'
        path = self.root / "recording.json"
        path.write_bytes(recording)
        rules = [self.root / name for name in ("bad", "broken", "good")]
        for rule in rules:
            rule.write_bytes(rule.name.encode())

        def fake(folder, command, *args, **kwargs):
            rule = (folder / retry.RULE).read_bytes()
            if args[0] == "--version":
                return b"blood 0.0.25"
            if args[0] == "build":
                self.assertFalse((folder / "target").exists())
                self.assertFalse((folder / "retry").exists())
                (folder / "retry").touch()
                seen.append(rule)
                if rule == b"bad":
                    raise ValueError("compile error")
                return b""
            mode = "--baseline" if rule == retry.IDENTITY_RULE else "--retry"
            self.assertEqual(args, (mode, "flight.json", "1"))
            self.assertEqual((folder / "flight.json").read_bytes(), recording)
            if rule == b"broken":
                return b"{}"
            return encode(report(loss=2 if rule == b"good" else None))

        out, err = io.StringIO(), io.StringIO()
        with patch.object(retry, "HERE", self.root), patch.object(retry, "run", fake), \
                patch.object(sys, "argv", ["retry.py", "--fork", "1", "--flight", str(path), *map(str, rules)]), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(retry.main(), 1)
        self.assertEqual(seen, [retry.IDENTITY_RULE, b"bad", b"broken", b"good"])
        self.assertIn("playing at boundary 4", out.getvalue())
        self.assertIn("lost at boundary 2", out.getvalue())
        self.assertEqual(err.getvalue().count("failed:"), 2)
        self.assertEqual(path.read_bytes(), recording)
        self.assertEqual((self.root / retry.RULE).read_bytes(), b"original")
        self.assertEqual((self.root / "target/retry").read_bytes(), b"user build")


if __name__ == "__main__":
    unittest.main()
