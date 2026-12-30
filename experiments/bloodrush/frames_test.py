"""Exercise the offline timing report without a browser or driver."""
import unittest

from frames import STILLS, TICKS, compare, driver, measurements, renderer_kind


def capture(ticks=TICKS):
    n = len(ticks)
    return dict(chrome="159", device="Example", driver=None, width=640, height=360, warmup=14,
                frames=list(ticks), states=[{"tick": t} for t in TICKS],
                cameras=[[0.0]*32 for _ in range(216)],
                queries=dict(available=True, issued=n), submit=[0.1]*n, wait=[2.0]*n, gpu=[None]*n)


class TimingTests(unittest.TestCase):
    def test_both_schedules_retain_zero_and_unknown_samples(self):
        for ticks in (STILLS, TICKS):
            run = capture(ticks)
            run["gpu"][1:3] = [0, 1.5]
            result = measurements(run, ticks == TICKS)
            self.assertEqual(result["gpu"], dict(count=2, median=0.75, p99=1.5, max=1.5))
            self.assertEqual(result["wait"]["count"], len(ticks))
            self.assertEqual(result["submit"]["count"], len(ticks))
        run = capture()
        run["queries"] = dict(available=False, issued=0)
        self.assertEqual(measurements(run, True)["gpu"], {"count": 0})

    def test_wrong_frame_or_state_fails_even_when_timings_are_complete(self):
        for ticks in [TICKS[1:], TICKS[:-1]+[107], TICKS[::-1], STILLS]:
            with self.assertRaisesRegex(ValueError, "schedule"):
                measurements(capture(ticks), True)
        for key in ("states", "cameras"):
            run = capture()
            run[key].pop()
            with self.assertRaises(ValueError):
                measurements(run, True)
        run = capture()
        run["states"][5]["tick"] = 7
        with self.assertRaisesRegex(ValueError, "boundaries"):
            measurements(run, True)
        run = capture()
        run["cameras"][114][0] = float("nan")
        with self.assertRaisesRegex(ValueError, "camera"):
            measurements(run, True)

    def test_query_counts_and_missing_or_invalid_samples(self):
        for key in ("submit", "wait", "gpu"):
            run = capture()
            run[key].pop()
            with self.assertRaises(ValueError):
                measurements(run, True)
            for value in [True, float("inf"), -1, float("nan")] + ([] if key == "gpu" else [None]):
                run = capture()
                run[key][7] = value
                with self.assertRaises(ValueError):
                    measurements(run, True)
        for enabled, issued in [(False, 1), (True, 109), (True, 0), (1, 108)]:
            run = capture()
            run["gpu"][1] = 0
            run["queries"] = dict(available=enabled, issued=issued)
            with self.assertRaisesRegex(ValueError, "query"):
                measurements(run, True)

    def test_driver_attribution_needs_a_single_matching_renderer(self):
        name = "ANGLE (Example, SwiftShader driver)"
        versioned = name[:-1]+"-5.0.0)"
        entry = dict(deviceString=versioned, driverVersion="5.0.0", driverVendor="SwANGLE")
        gpu = dict(devices=[entry], auxAttributes=dict(glRenderer=versioned))
        self.assertEqual(renderer_kind(name), "software")
        self.assertEqual(renderer_kind("unknown"), "unverified")
        self.assertEqual(driver(name, gpu), dict(vendor="SwANGLE", version="5.0.0"))
        self.assertEqual(driver(name, gpu), driver(versioned, gpu))
        for masked in ("unknown", "ANGLE (Example, other)", ""):
            self.assertIsNone(driver(masked, gpu))
        self.assertIsNone(driver(name, dict(gpu, devices=[entry, entry])))
        self.assertIsNone(driver(name, dict(gpu, auxAttributes={})))
        self.assertIsNone(driver(name, {}))

    def test_different_driver_fails_and_old_evidence_retains_state_checks(self):
        run, other = capture(), capture()
        run["driver"] = dict(vendor="example", version="1")
        other["driver"] = dict(vendor="example", version="2")
        with self.assertRaisesRegex(ValueError, "driver"):
            compare(run, other)
        del other["driver"], other["queries"]
        measurements(other, True, legacy=True)
        compare(run, other)
        other["states"][107]["hp"] = 1
        with self.assertRaisesRegex(ValueError, "tick 108"):
            compare(run, other)


if __name__ == "__main__":
    unittest.main()
