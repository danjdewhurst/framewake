"""Run with python3 -IB release/test_record_retry.py PATH_TO_FIREFLY."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


def snapshot(root):
    return {str(p.relative_to(root)): p.readlink() if p.is_symlink() else
            None if p.is_dir() else p.read_bytes() for p in root.rglob("*")}


def test(firefly, root):
    def run(*args):
        return subprocess.run([firefly, *args], cwd=root, env={"PATH": ""},
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=15, umask=0o022)

    def output(*args):
        result = run(*args)
        assert result.returncode == 0, result
        return result.stdout

    def record(dest, source="flight", fork="137"):
        result = run("--record-retry", source, fork, dest)
        assert not result.stdout, result
        if result.returncode:
            assert result.returncode == 1 and result.stderr.strip(), result
        return result.returncode

    flight = output("--straight")
    (root / "flight").write_bytes(flight)
    assert json.loads(flight) == {"firefly": 1, "inputs": "." * 144}

    # The stock rule is identity. Both sides must reproduce every ordinary tick.
    ticks = json.loads(output("--baseline", "flight", "137"))["ticks"]
    assert [t["tick"] for t in ticks] == list(range(144))
    assert [t["boundary"] for t in ticks] == list(range(1, 145))
    evidence = dict(evidence=1, course=1, flight=json.loads(flight), fork=137,
                    baseline=ticks, candidate=ticks,
                    comparison=dict(first=None, last=None, field=None, left=None, right=None,
                                    differing=0, unmatched=0))
    expected = json.dumps(evidence, separators=(",", ":")).encode() + b"\n"
    assert record("saved") == 0
    assert stat.S_IMODE((root / "saved").lstat().st_mode) == 0o600
    assert snapshot(root) == {"flight": flight, "saved": expected}
    summary = output("--show", "saved")
    assert b"Baseline (fork 137): lost at boundary 144, score 1" in summary, summary
    assert b"Candidate: lost at boundary 144, score 1" in summary, summary
    assert b"trace boundaries 1..144, 0 differing, 0 unmatched baseline" in summary, summary

    (root / "existing").write_bytes(b"keep")
    (root / "link").symlink_to("existing")
    (root / "dangling").symlink_to("missing")
    (root / "directory").mkdir()
    (root / "invalid").write_bytes(flight.replace(b".", b"?", 1))
    (root / "alias").symlink_to("flight")
    (root / "long").write_bytes(flight.ljust(65537))
    (root / "bad-tail").write_bytes(flight.replace(b'."', b'?"'))
    (root / "truncated").write_bytes(flight.rstrip()[:-1])
    (root / "extra").write_bytes(b'{"firefly":1,"inputs":"U","course":2}')
    (root / "duplicate").write_bytes(b'{"firefly":1,"inputs":"D","inputs":"U"}')
    before = snapshot(root)
    for dest in ("flight", "existing", "link", "dangling", "directory"):
        assert record(dest) == 1, dest
    for source in ("invalid", "truncated", "directory", "alias", "long", "bad-tail", "extra", "duplicate"):
        assert record("rejected", source, fork="0") == 1, source
    for fork in ("-1", "144", "bad"):
        assert record("rejected", fork=fork) == 1, fork
    assert snapshot(root) == before

    def compete():
        code = record("race")
        # A loser may return before publication. Any visible file must be complete.
        path = root / "race"
        if code == 0 or path.exists():
            assert path.read_bytes() == expected
        return code

    with ThreadPoolExecutor(max_workers=4) as pool:
        writers = [pool.submit(compete) for _ in range(4)]
        codes = [writer.result() for writer in writers]
    assert sorted(codes) == [0, 1, 1, 1], codes
    assert snapshot(root) == {**before, "race": expected}

    noisy = "UDB" * 20 + "." * 30 + "U" * 6 + "B" * 54 + "D"
    original = flight.replace(b"." * 144, noisy.encode())
    (root / "noisy").write_bytes(original)

    def check_loss(source):
        hit = json.loads(output("--explain", source, "150"))
        assert (hit["tick"], hit["status"]) == (150, "lost"), hit
        loss, = (event for event in hit["events"] if event["kind"] == "loss")
        target = loss["target"]
        assert (target["actor"]["kind"], target["index"]) == ("thorn", 4), hit

    check_loss("noisy")
    for dest, budget, remaining in (("partial", ["1"], 121), ("reduced", [], 7),
                                    ("maximum", ["4096"], 7)):
        line, = output("--reduce-loss", "noisy", dest, *budget).splitlines()
        report = json.loads(line)
        attempts = report["attempts"]
        assert type(attempts) is int and 1 <= attempts <= 4096, report
        assert report == dict(tick=150, thorn=4, initial=121, remaining=remaining,
                              attempts=attempts, complete=remaining == 7), report
        path = root / dest
        assert stat.S_IMODE(path.lstat().st_mode) == 0o600
        saved = json.loads(path.read_bytes())
        controls = saved["inputs"]
        assert saved == {"firefly": 1, "inputs": controls}
        assert all(new in (old, ".") for old, new in zip(noisy, controls, strict=True))
        assert len(controls) - controls.count(".") == remaining
        if dest == "partial":
            assert attempts == 1 and controls == noisy
        assert (root / "noisy").read_bytes() == original
        check_loss(dest)

    (root / "unfinished").write_bytes(original.replace(noisy.encode(), b"U"))
    (root / "unsupported").write_bytes(original.replace(b'"firefly":1', b'"firefly":2'))
    before = snapshot(root)

    def reject(source="noisy", dest="rejected", *budget):
        result = run("--reduce-loss", source, dest, *budget)
        assert result.returncode == 1 and result.stderr.strip(), result
        assert snapshot(root) == before, result.args

    for source in ("invalid", "long", "unsupported", "unfinished", "missing", "alias"):
        reject(source)
    for dest in ("noisy", "existing", "link", "dangling", "partial"):
        reject(dest=dest)
    for budget in ("", "-1", "0", "1x", "4097", "18446744073709551617"):
        reject("noisy", "rejected", budget)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions for the record test")
    with tempfile.TemporaryDirectory() as folder:
        test(Path(sys.argv[1]).resolve(), Path(folder))
