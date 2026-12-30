"""Synthetic v1 reports. Run with python3 -m unittest display_report_test."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import display_report as display


def sample(host="web"):
    linux = host == "linux"
    frames = [[i, 1000 / 60 if i else None, 2, 1 if linux else None, None]
              for i in range(1287)]
    return dict(version=1, host=host, renderer="Synthetic", context="GL test",
                width=1280, height=720, swap_interval=1 if linux else None,
                double_buffer=False if linux else None, samples=0,
                verified_ticks=1286, cells=31, status=3, frames=frames)


class DisplayReportTest(unittest.TestCase):
    def run_cli(self, data):
        with TemporaryDirectory() as directory:
            path = Path(directory, "report.json")
            path.write_bytes(data)
            return subprocess.run([sys.executable, display.__file__, path],
                                  capture_output=True, text=True, check=False)

    def test_web_summary(self):
        report = sample()
        report.update(width=1920, height=1080)
        frames = report["frames"]
        frames[59][2:] = [15, None, 999]
        frames[60][1] = 17
        for i in range(20):
            frames[60+i][4] = 20-i
        result = self.run_cli(json.dumps(report).encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("Host timing only", "web renderer Synthetic context GL test",
                     "surface 1920x1080", "verified ticks 1286, cell mask 31",
                     "boundaries 0..1286", "interval 1227/1227",
                     "host through submission 1227/1227 median 2.000 p95 2.000 p99 2.000 max 2.000",
                     "swap 0/1227 unavailable",
                     "GPU 20/1227 median 10.000 p95 19.000 p99 20.000 max 20.000",
                     "intervals over 1000/60 ms 1"):
            self.assertIn(text, result.stdout)

    def test_tail_rank_excludes_warmup_and_missing_samples(self):
        report = sample("linux")
        frames = report["frames"]
        frames[59][4] = 999
        for i in range(100):
            frames[60+2*i][4] = 100-i
        result = self.run_cli(json.dumps(report).encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("GPU 100/1227 median 50.000 p95 95.000 p99 99.000 max 100.000", result.stdout)

    def test_linux_summary(self):
        report = sample("linux")
        frames = report["frames"]
        del frames[:8]
        frames[0][1] = None
        frames[1][0] = 8
        frames[2][0] = 16
        del frames[3:8]
        result = self.run_cli(json.dumps(report).encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("swap interval 1", "boundaries 8..1286",
                     "swap 1214/1214 median 1.000", "GPU 0/1214 unavailable"):
            self.assertIn(text, result.stdout)

    def test_linux_full_hd(self):
        report = sample("linux")
        display.validate(report | dict(width=1920, height=1080))
        with self.assertRaises(ValueError):
            display.validate(report | dict(width=1920))

    def test_eight_hour_soak_summary(self):
        # Synthetic coverage of the reporting limit, with a stall at each
        # restart. The first frame has no previous start to compare against.
        row = dict(frames=1287, intervals=1287, verified_ticks=1286, active_ms=21434,
                   over_budget=3, stalls_100ms=1, p95_interval_ms=16.5, max_interval_ms=101,
                   max_through_finish_ms=15, gpu_samples=1240, rss_kib=150000)
        n = 1344
        rows = [row | dict(intervals=1286)] + [row] * (n-1)
        report = dict(version=1, kind="soak", host="linux", width=1920, height=1080,
                      renderer="llvmpipe", vendor="Mesa", context="GL test", video_driver="offscreen",
                      double_buffer=False, swap_interval=1, samples=0, renderer_class="software",
                      requested_seconds=28800, finish_each_frame=True, hardware_qualified=False,
                      completed_deliveries=n, deliveries=rows, initial_rss_kib=90000, peak_rss_kib=160000,
                      elapsed_ms=n*21600, active_ms=n*21434, frames=n*1287, verified_ticks=n*1286,
                      over_budget=n*3, stalls_100ms=n)
        result = self.run_cli(json.dumps(report).encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("1344 deliveries", "offscreen software", "final 150000", "at least 100 ms 1344"):
            self.assertIn(text, result.stdout)
        # Keep totals consistent so only the interval statistics can fail.
        for changes in (dict(max_interval_ms=17), dict(p95_interval_ms=17),
                        dict(stalls_100ms=0), dict(over_budget=65),
                        dict(stalls_100ms=65, over_budget=65, p95_interval_ms=99)):
            bad = rows[:-1] + [row | changes]
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                display.summarize(report | dict(deliveries=bad,
                    over_budget=sum(r["over_budget"] for r in bad),
                    stalls_100ms=sum(r["stalls_100ms"] for r in bad)))
        # Six-decimal output can round to a threshold from either side.
        rounded = row | dict(max_interval_ms=100, p95_interval_ms=16.666667)
        for stalls, late in [(0,64), (1,65)]:
            last = rounded | dict(stalls_100ms=stalls, over_budget=late)
            sample = report | dict(deliveries=rows[:-1]+[last],
                                   stalls_100ms=n-1+stalls, over_budget=(n-1)*3+late)
            result = self.run_cli(json.dumps(sample).encode())
            self.assertEqual(result.returncode, 0, result.stderr)
        for changes in (dict(requested_seconds=28801), dict(deliveries=rows[:-1]),
                        dict(hardware_qualified=True), dict(active_ms=28799999),
                        dict(verified_ticks=1), dict(peak_rss_kib=1),
                        dict(deliveries=[row] * n), dict(stalls_100ms=n+1),
                        dict(deliveries=rows[:-1] + [row | dict(p95_interval_ms=float("nan"))])):
            with self.assertRaises(ValueError):
                display.summarize(report | changes)

    def test_schema(self):
        report = sample()
        for changes in (dict(version=True), dict(version=2), dict(extra=1),
                        dict(host="mac"), dict(renderer=" "), dict(context=3),
                        dict(width=True), dict(height=0), dict(width=1921),
                        dict(height=1081), dict(swap_interval=0), dict(cells=30),
                        dict(verified_ticks=1286.0), dict(status=2)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                display.validate(report | changes)
        del report["status"]
        with self.assertRaises(ValueError):
            display.validate(report)
        report = sample("linux")
        for changes in (dict(width=1279), dict(height=721), dict(swap_interval=False)):
            with self.assertRaises(ValueError):
                display.validate(report | changes)

    def test_catch_up_limits(self):
        for host, limit in (("web", 12), ("linux", 8)):
            report = sample(host)
            frames = report["frames"]
            del frames[1:limit]
            display.validate(report)
            del frames[1]
            with self.assertRaises(ValueError):
                display.validate(report)

    def test_surface(self):
        for host, bad in (("web", True), ("linux", 0), ("linux", None)):
            report = sample(host)
            with self.assertRaises(ValueError):
                display.validate(report | dict(double_buffer=bad))
        with self.assertRaises(ValueError):
            display.validate(sample() | dict(samples=-1))
        report = sample("linux")
        report["frames"][90][1] += 30000
        # Even a long stall is valid when all owed ticks were paid in order.
        display.validate(report)

    def test_frames(self):
        for host, index, column, value in (
            ("web", 0, 0, 1), ("linux", 0, 0, 9),
            ("web", 7, 0, 5), ("web", 1, 0, True),
            ("web", -1, 0, 1287), ("web", 0, 1, 0), ("web", 1, 1, None),
            ("web", 2, 1, -1), ("web", 3, 2, None), ("web", 60, 2, False),
            ("linux", 1, 3, None), ("web", 1, 3, 0), ("linux", 1, 3, -1),
            ("linux", 1, 3, 16), ("web", 3, 2, 18), ("linux", -1, 2, 89000),
            ("web", 4, 4, float("nan")), ("linux", 1, 2, float("inf")),
            ("linux", 2, 4, "0"), ("web", 1, 1, 1e6),
        ):
            report = sample(host)
            report["frames"][index][column] = value
            with self.subTest(host=host, index=index, column=column, value=value):
                with self.assertRaises(ValueError):
                    display.validate(report)

    def test_run_limits(self):
        report = sample()
        frames = report["frames"]
        frames[0][2] = 0
        idle = [[0, 0, 0, None, None]] * (32768 - len(frames))
        full = frames[:1] + idle + frames[1:]
        display.validate(report | dict(frames=full))
        for invalid in (None, [], [[0]], frames[:-1], frames + [frames[-1]],
                        full[:1] + idle[:1] + full[1:]):
            with self.assertRaises(ValueError):
                display.validate(report | dict(frames=invalid))
        for frame in frames[1:]:
            frame[1] = 1
        with self.assertRaises(ValueError):
            display.validate(report)

    def test_bad_files(self):
        valid = json.dumps(sample()).encode()
        for data in (b'{', b'[]', b'\xff', b'{"version":1,' + valid[1:],
                     b' ' * display.MAX_BYTES + valid):
            result = self.run_cli(data)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
