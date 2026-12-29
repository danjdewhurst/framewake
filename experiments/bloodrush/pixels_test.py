"""Exercise the saved pixel reader without a game, browser or Playwright."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from pixels import owner_name, pick


class PixelTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.meta = dict(format="foundry-pixel-1", history="original", state={"tick": 43},
                         boundary=43, width=320, height=180, sha256={})
        self.tags = bytearray(320*180*16)
        colours = bytearray(len(self.tags))
        # Bottom-up WebGL samples of the top right pixel, in reading order.
        for index, tag, red in [(359*640+638, 9, 30), (359*640+639, 9, 40),
                                (358*640+638, 8002, 50), (358*640+639, 8000, 62)]:
            self.tags[4*index:4*index+4] = tag.to_bytes(3, "little")+b"\xff"
            colours[4*index:4*index+4] = bytes([red, 20, 255, 255])
        self.store("tags.bin", self.tags)
        self.store("rgba.bin", colours)
        self.store("frame.png", b"image")

    def store(self, name, data):
        (self.root/name).write_bytes(data)
        self.meta["sha256"][name] = hashlib.sha256(data).hexdigest()
        (self.root/"capture.json").write_text(json.dumps(self.meta))

    def test_edge_samples_and_rounding(self):
        value = pick(self.root, 319, 0)
        self.assertEqual((value["boundary"], value["tick"]), (43, 42))
        self.assertEqual(value["rgb"], [46, 20, 255])
        self.assertEqual([(s["owner"], s["material"], s["rgb"][0]) for s in value["samples"]],
                         [("sky", "sky", 30), ("sky", "sky", 40),
                          ("drone/0", "emissive", 50), ("drone/0", "metal", 62)])

    def test_replacements_keep_the_source_ordinal(self):
        self.assertEqual(owner_name(1001), "drone/1")
        self.assertEqual(owner_name(10000+64+9), "burst/1/spark/1")
        self.assertEqual(owner_name(10000+50), "burst/0/smoke/4")
        with self.assertRaises(ValueError):
            owner_name(10000+51)

    def test_refuse_outside_missing_changed_and_short_planes(self):
        for x, y in [(-1, 0), (320, 0), (319, -1), (319, 180), (0, 0)]:
            with self.assertRaises(ValueError):
                pick(self.root, x, y)
        (self.root/"tags.bin").write_bytes(bytes(len(self.tags)))
        with self.assertRaisesRegex(ValueError, "Changed capture"):
            pick(self.root, 319, 0)
        self.store("tags.bin", self.tags[:-1])
        with self.assertRaisesRegex(ValueError, "sample planes"):
            pick(self.root, 319, 0)


if __name__ == "__main__":
    unittest.main()
