"""Check the report reader with synthetic SDL observations and batch counts."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


CHECK = Path(__file__).with_name("check_flights.py").resolve()
INPUTS = ("." * 90 + "U" * 20 + "." * 80 + "D" * 40 + "." * 100 + "U" * 20 +
          "." * 100 + "U" * 26 + "." * 74 + "D" * 48 + "." * 62 + "U" * 26 +
          "." * 79 + "U" * 20 + "." * 70 + "D" * 26 + "." * 64 + "D" * 22 +
          "." * 58 + "U" * 30 + "." * 50 + "D" * 16 + "." * 79)
RECORDING = b'{"firefly":1,"inputs":"' + INPUTS.encode() + b'"}\n'
DIGEST = hashlib.sha256(RECORDING).hexdigest()
DEVICE = dict(sdl_version="2.32.10", video_driver='test "screen"', audio_driver="test sound",
              renderer="software", window_width=768, window_height=432, output_width=1536,
              output_height=864, display_index=0, display_width=1920, display_height=1080,
              refresh_hz=60, keyboard_focus=True)


def report(mode):
    lines = [f"mode={mode} sha256={DIGEST} warmup=1 flights=3"]
    for i in range(4):
        pair = json.dumps(dict(start=DEVICE, end=DEVICE))
        lines.append(f"device flight={i} driver=unverified redraw_requests={i} data={pair}")
        if not i:
            continue
        if mode == "paced":
            lines.append(f"flight={i} work samples=1200 median_ns=780000 p99_ns=16670000 "
                         "max_ns=31670000 max_boundary=1 over_budget=12 missed_deadlines=22")
            lines.append(f"flight={i} present_intervals samples=1199 median_ns=16666000 "
                         "p99_ns=20000000 max_ns=51670000 max_boundary=1200 over_budget=250")
            frames = "presentations=1200 ticks_per_present=0:0,1:1200,2:0,3:0,4:0"
        else:
            frames = "presentations=501 ticks_per_present=0:1,1:0,2:300,3:200,4:0"
        lines.append(f"flight={i} ticks=1200 {frames} boundaries=1201 dropped_ticks=0 "
                     "audio_overflows=0 heap_allocs=0 heap_bytes=0 buffer_copies=0 passed=true")
    return "\n".join(lines) + "\n"


def test(folder):
    Path(folder, "input").write_bytes(RECORDING)
    for mode in ("normal", "paced"):
        Path(folder, mode + ".out").write_text(report(mode))
        Path(folder, mode + ".status").write_text("0\n")
        Path(folder, mode + ".err").touch()

    def expect(code, contains, name=None, old="", new=""):
        if name:
            path = folder / name
            source = path.read_text()
            assert old in source and old != new, (name, old)
            path.write_text(source.replace(old, new, 1))
        proc = subprocess.run([sys.executable, "-IB", CHECK, "input", "."], cwd=folder,
                              capture_output=True, text=True, timeout=10)
        assert proc.returncode == code and contains in proc.stdout + proc.stderr, proc
        assert "Traceback" not in proc.stderr, proc
        if name:
            path.write_text(source)

    expect(0, "normal flight=3 redraw_requests=3")
    expect(1, "paced exited 1", "paced.status", "0", "1")
    expect(1, "invalid normal.status", "normal.status", "0", "256")
    expect(1, "normal.err", "normal.err", "", "Warm-up audio_overflows=1\n")
    expect(1, "unmodified", "input", "..", "BB")
    expect(1, "normal header", "normal.out", DIGEST, "0" * 64)
    expect(1, "normal header", "normal.out", "mode=normal", "mode=paced")
    expect(1, "dummy driver", "normal.out", "driver=unverified", "driver=dummy")
    expect(1, "non-device", "paced.out", "test sound", "dummy")
    expect(1, "focus", "normal.out", '"keyboard_focus": true', '"keyboard_focus": false')
    expect(3, "keyboard_focus", "normal.out", ', "keyboard_focus": true', "")
    expect(3, "keyboard_focus", "paced.out", '"keyboard_focus": true', '"keyboard_focus": null')
    expect(3, "refresh_hz", "normal.out", '"refresh_hz": 60', '"refresh_hz": null')
    expect(3, "device observations", "paced.out", json.dumps(DEVICE), "null")
    expect(1, "below 60", "normal.out", '"refresh_hz": 60', '"refresh_hz": 59')
    expect(1, "output_width changed", "normal.out", '"output_width": 1536', '"output_width": 768')
    expect(1, "invalid display_index", "paced.out", '"display_index": 0', '"display_index": false')
    expect(1, "duplicate", "paced.out", '"start":', '"start": null, "start":')
    expect(1, "over-budget", "paced.out", "over_budget=12", "over_budget=13")
    expect(1, "work p99", "paced.out", "16670000 max_ns=31670000 max_boundary=1 over_budget=12",
           "16670001 max_ns=31670000 max_boundary=1 over_budget=13")
    expect(1, "deadline", "paced.out", "missed_deadlines=22", "missed_deadlines=12")
    expect(0, "normal flight=3", "paced.out", "missed_deadlines=22", "missed_deadlines=13")
    expect(1, "redraw count", "normal.out", "presentations=501 ticks_per_present=0:1",
           "presentations=503 ticks_per_present=0:3")
    expect(0, "normal flight=3", "normal.out", "presentations=501 ticks_per_present=0:1",
           "presentations=502 ticks_per_present=0:2")
    for version in ("2.0.16", "3.0.0", "2.0", "2.256.1"):
        expect(1, "SDL", "normal.out", "2.32.10", version)
    for name in ("paced.out", "normal.out"):
        path = folder / name
        path.write_text(path.read_text().replace("2.32.10", "2.0.18"))
    expect(0, "normal flight=3")
    expect(1, "median", "paced.out", "median_ns=16666000", "median_ns=18200000")
    expect(1, "too short", "paced.out", "median_ns=16666000", "median_ns=1000000")
    expect(1, "first peak", "paced.out", "p99_ns=20000000", "p99_ns=51670000")
    expect(1, "work peak", "paced.out", "31670000 max_boundary=1", "60000000 max_boundary=2")
    expect(1, "deadline", "paced.out", "31670000 max_boundary=1", "1000000000 max_boundary=1")
    expect(1, "deadline", "paced.out", "51670000 max_boundary=1200", "1000000000 max_boundary=2")
    expect(1, "peak boundary", "paced.out", "max_boundary=1200", "max_boundary=1")
    expect(1, "sample count", "paced.out", "samples=1199", "samples=1200")
    expect(1, "initial draw", "normal.out", "presentations=501 ticks_per_present=0:1",
           "presentations=500 ticks_per_present=0:0")
    expect(1, "one tick", "paced.out", "0:0,1:1200,2:0", "0:1,1:1198,2:1")
    expect(1, "histogram", "normal.out", "2:300,3:200", "2:299,3:201")
    expect(1, "successful flight", "normal.out", "heap_allocs=0", "heap_allocs=1")
    expect(1, "observations", "normal.out", "device flight=2", "device flight=1")
    current = (folder / "paced.out").read_text()
    expect(1, "extra", "paced.out", current, current + "extra\n")
    (folder / "normal.status").unlink()
    expect(1, "missing file")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    with TemporaryDirectory() as tmp:
        test(Path(tmp))
    print("Paired flight report checks passed.")
