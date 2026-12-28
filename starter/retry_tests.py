"""Run with python3 -B retry_tests.py. No compiler required."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
import io
import json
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
        for i in (1, 3):
            obj["ticks"][i]["requested"]["y"] = -2
        summary = retry.compare(self.original, self.candidate(obj))
        self.assertIn("2 differing", summary)
        self.assertIn("boundary 2 (requested.y 0 -> -2), last at 4", summary)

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
        obj["ticks"][0]["requested"]["y"] = 2
        with self.assertRaisesRegex(ValueError, "pre-fork"):
            self.candidate(obj)
        obj = report(fork=0)
        obj["ticks"][0].update(before=actor(106), resolved=vector(-2))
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


class Launcher(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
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

    def test_process_limits(self):
        for script, error in (("import time; time.sleep(5)", subprocess.TimeoutExpired),
                              ("print('x'*5000)", ValueError),
                              ("import sys; sys.stderr.write('x'*5000)", ValueError),
                              ("import os; os.kill(os.getpid(), 9)", ValueError),
                              ("raise SystemExit(3)", ValueError)):
            with self.subTest(script=script), self.assertRaises(error):
                retry.run(self.root, sys.executable, "-c", script, timeout=0.5, limit=1024)

    def test_straight_default(self):
        inputs = "." * 144
        original = report(inputs, 137, loss=144)
        assisted = report(inputs, 137)
        y = 104
        for tick in assisted["ticks"][137:]:
            dy = -2 if y > 92 else 0
            tick.update(before=actor(y), after=actor(y + dy), requested=vector(dy), resolved=vector(dy))
            y += dy
        args = argparse.Namespace(fork=137, flight=None, rules=[self.root / retry.RULE])
        out = io.StringIO()
        with patch.object(retry, "build"), redirect_stdout(out), patch.object(
                retry, "run", side_effect=[encode(original["flight"]), encode(original), encode(assisted)]) as run:
            self.assertEqual(retry.retry(self.root, args), 0)
        self.assertEqual(run.call_args_list[0].args[1:], ("./retry", "--straight"))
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
            self.assertEqual(args, ("--retry", "flight.json", "1"))
            self.assertEqual((folder / "flight.json").read_bytes(), recording)
            if rule == b"broken":
                return b"{}"
            return encode(report(loss=2 if rule == b"good" else None))

        out, err = io.StringIO(), io.StringIO()
        with patch.object(retry, "HERE", self.root), patch.object(retry, "run", fake), \
                patch.object(sys, "argv", ["retry.py", "--fork", "1", "--flight", str(path), *map(str, rules)]), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(retry.main(), 1)
        self.assertEqual(seen, [b"original", b"bad", b"broken", b"good"])
        self.assertIn("playing at boundary 4", out.getvalue())
        self.assertIn("lost at boundary 2", out.getvalue())
        self.assertEqual(err.getvalue().count("failed:"), 2)
        self.assertEqual(path.read_bytes(), recording)
        self.assertEqual((self.root / retry.RULE).read_bytes(), b"original")
        self.assertEqual((self.root / "target/retry").read_bytes(), b"user build")


if __name__ == "__main__":
    unittest.main()
