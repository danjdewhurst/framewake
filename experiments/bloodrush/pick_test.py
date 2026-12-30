"""Run python3 -EB experiments/bloodrush/pick_test.py /path/to/compiled-picker."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pixels


class PickerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.manifest = self.folder / "capture.json"
        self.frame(320, 43)

    def frame(self, width, boundary):
        height = width * 9 // 16
        self.info = dict(format="foundry-pixel-1", history="original", width=width,
                         height=height, boundary=boundary, state={"tick": boundary}, sha256={})
        self.tags = bytearray(width * height * 16)
        self.rgba = bytearray(len(self.tags))
        self.pixel(0, 0, (1, 2, 10, 11))
        self.save()

    def pixel(self, x, y, owners, materials=(0, 1, 2, 3)):
        # Channel sums leave remainders 1, 2 and 3. The tie rounds up.
        colours = ((0, 255, 255), (255, 255, 254), (1, 0, 252), (1, 0, 254))
        stride = 8 * self.info["width"]
        top = len(self.tags) - (2*y + 1)*stride + 8*x
        for i, offset in enumerate((top, top+4, top-stride, top-stride+4)):
            tag = owners[i]*8 + materials[i]
            self.tags[offset:offset+4] = tag.to_bytes(3, "little") + b"\xff"
            self.rgba[offset:offset+4] = bytes((*colours[i], 255))

    def save(self):
        # The reader checks the frame digest without decoding the image.
        for name, data in (("frame.png", b"image"), ("tags.bin", self.tags), ("rgba.bin", self.rgba)):
            (self.folder / name).write_bytes(data)
            self.info["sha256"][name] = hashlib.sha256(data).hexdigest()
        self.manifest.write_text(json.dumps(self.info, indent=2) + "\n")

    def invoke(self, *args):
        return subprocess.run([PICKER, self.folder, *map(str, args)], capture_output=True,
                              timeout=10, stdin=subprocess.DEVNULL)

    def parity(self, x, y):
        expected = pixels.pick(self.folder, x, y)
        self.assertEqual(expected["rgb"], [64, 128, 254])
        result = self.invoke(x, y)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), expected)

    def refuse(self, *args):
        result = self.invoke(*args)
        self.assertGreater(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"")

    def test_edges_and_owners(self):
        self.frame(320, 1)
        self.pixel(319, 0, (1000, 1999, 2000, 2999), (4, 5, 3, 0))
        self.pixel(0, 179, (10000, 10001, 10007, 10008))
        self.pixel(112, 57, (10035, 10036, 10045, 10046))
        self.pixel(319, 179, (10050, 10064, 10073, 10000 + 32611*64 + 46))
        self.save()
        for point in ((0, 0), (319, 0), (0, 179), (112, 57), (319, 179)):
            with self.subTest(point=point):
                self.parity(*point)
        self.frame(640, 108)
        self.pixel(639, 17, (13, 16, 19, 22))
        self.pixel(31, 359, (28, 100, 101, 102))
        self.save()
        self.parity(639, 17)
        self.parity(31, 359)

    def test_arguments(self):
        self.parity(0, 0)
        for args in ((), (0,), (0, 0, 0), (-1, 0), (320, 0), (0, -1), (0, 180),
                     ("", 0), ("0x", 0), (0, "0.0"), (2**64, 0)):
            with self.subTest(args=args):
                self.refuse(*args)

    def test_manifest(self):
        changes = [
            dict(format="foundry-pixel-2"), dict(history="branch"), dict(width=321),
            dict(height=179), dict(width=320.0), dict(boundary="43"), dict(state={}),
            dict(state={"tick": 42}), dict(state={"tick": 43.0}), dict(sha256={}), dict(sha256=None),
            *(dict(boundary=t, state={"tick": t}) for t in (0, 109, True)),
        ]
        for change in changes:
            with self.subTest(change=change):
                self.manifest.write_text(json.dumps(self.info | change))
                self.refuse(0, 0)
        for raw in (b"[]", b"{", json.dumps(self.info).encode() + b" trailing", b"\xff"):
            with self.subTest(raw=raw):
                self.manifest.write_bytes(raw)
                self.refuse(0, 0)
        self.manifest.write_text(json.dumps(self.info).ljust(65537))
        self.refuse(0, 0)
        self.manifest.unlink()
        self.refuse(0, 0)

    def test_integrity_and_lengths(self):
        for name in ("frame.png", "tags.bin", "rgba.bin"):
            path = self.folder / name
            data = path.read_bytes()
            with self.subTest(changed=name):
                # Same length, and outside the queried samples for both planes.
                path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
                self.refuse(0, 0)
            with self.subTest(missing=name):
                path.unlink()
                self.refuse(0, 0)
            if name != "frame.png":
                for bad in (data[:-1], data + b"\0"):
                    with self.subTest(plane=name, size=len(bad)):
                        path.write_bytes(bad)
                        self.info["sha256"][name] = hashlib.sha256(bad).hexdigest()
                        self.manifest.write_text(json.dumps(self.info))
                        self.refuse(0, 0)
            self.save()

    def test_size_bound_with_matching_png_digest(self):
        image = bytes(4194305)
        (self.folder / "frame.png").write_bytes(image)
        self.info["sha256"]["frame.png"] = hashlib.sha256(image).hexdigest()
        self.manifest.write_text(json.dumps(self.info))
        self.refuse(0, 0)

    def test_samples(self):
        self.refuse(1, 0)
        for owner in (0, 29, 999, 3000, 9999, 10051, 10063):
            with self.subTest(owner=owner):
                self.pixel(0, 0, (1, 2, 10, owner))
                self.save()
                self.refuse(0, 0)
        for material in (6, 7):
            with self.subTest(material=material):
                self.pixel(0, 0, (1, 2, 10, 11), (0, 1, material, 3))
                self.save()
                self.refuse(0, 0)
        for name, plane in (("rgba", self.rgba), ("tags", self.tags)):
            with self.subTest(alpha=name):
                self.pixel(0, 179, (1, 2, 10, 11))
                plane[7] = 254
                self.save()
                self.refuse(0, 179)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: pick_test.py /path/to/compiled-picker")
    PICKER = Path(sys.argv.pop()).resolve(strict=True)
    unittest.main()
