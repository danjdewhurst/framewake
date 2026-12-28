"""Force GL failures in the built offscreen probe without changing the driver."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class NativeFailures(unittest.TestCase):
    def test_gl_failure_stops_before_output(self):
        cases = {
            "create program": "U glCreateProgram(void) { return 0; }",
            "create shader": "U glCreateShader(U type) { return 0; }",
            "draw/readback": """
                void glReadPixels(int x,int y,int w,int h,U format,U type,void *pixels) {
                    glEnable(~0u); /* GL_INVALID_ENUM */
                }""",
        }
        with tempfile.TemporaryDirectory() as directory:
            shim = Path(directory) / "failure.so"
            for diagnostic, stub in cases.items():
                with self.subTest(diagnostic=diagnostic):
                    subprocess.run(["cc", "-shared", "-fPIC", "-x", "c", "-", "-o", shim],
                                   input='#include "linux.h"\n' + stub, text=True, check=True)
                    env = dict(os.environ, SDL_VIDEODRIVER="offscreen", LD_PRELOAD=str(shim))
                    result = subprocess.run(["timeout", "--kill-after=2s", "10s", "target/instances"],
                                            env=env, text=True, capture_output=True)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn(diagnostic + " failed", result.stderr)
                    self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
