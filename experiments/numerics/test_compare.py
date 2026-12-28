import unittest

import numpy as np

from compare import reference, require_equal


class TraceComparison(unittest.TestCase):
    def test_wrong_velocity_on_second_late_landing(self):
        phase = np.arange(122) % 61 + 1
        trace = np.column_stack((np.maximum(0, phase * (60 - phase)) / 600,
                                 np.where(phase < 60, (30 - phase) / 5, 0))).astype("<f4")
        trace[120] = [1e-6, -6]
        reference("f32", 8, trace)
        trace[120, 1] = -100
        with self.assertRaisesRegex(RuntimeError, "invalid velocity"):
            reference("f32", 8, trace)

    def test_signed_zero_precedes_later_position_difference(self):
        for dtype in ("<f4", "<f8"):
            expected = np.zeros((4, 2), dtype=dtype)
            actual = expected.copy()
            actual[1, 1] = -0.0
            actual[2, 0] = 1
            with self.assertRaisesRegex(RuntimeError, "tick=2 field=z expected=0x0 got=0x8"):
                require_equal(expected, actual, ["x", "z"], "motion")

    def test_hidden_carry_divergence_with_equal_endpoints(self):
        expected = np.zeros((3, 4), dtype="<i4")
        actual = expected.copy()
        actual[1, 2] = -1
        with self.assertRaisesRegex(RuntimeError, "tick=2 field=rx expected=0x0 got=0xffffffff"):
            require_equal(expected, actual, ["x", "z", "rx", "rz"], "motion")


if __name__ == "__main__":
    unittest.main()
