"""Check two complete deliveries on the Linux offscreen display probe."""
import json
from pathlib import Path
import subprocess
import sys

import display_report


def verify(report):
    display_report.summarize(report)
    assert report["requested_seconds"] == 1 and report["video_driver"] == "offscreen"
    if "llvmpipe" in report["renderer"]:
        assert report["renderer_class"] == "software"
    assert report["verified_ticks"] == 2572 and report["peak_rss_kib"] > 0


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Assertions required")
    command = [Path(sys.argv[1]).resolve(strict=True), "--soak-1080p"]
    for invalid in ([], ["0"], ["-1"], ["1s"], ["+1"], [" 1"], ["28801"], ["1", "2"]):
        result = subprocess.run(command + invalid, capture_output=True, timeout=5)
        assert result.returncode == 2 and b"usage:" in result.stderr and not result.stdout
    verify(json.loads(subprocess.check_output(command + ["1"], timeout=190)))
    print("Two 1080p deliveries verified in one process. No hardware qualification.")
