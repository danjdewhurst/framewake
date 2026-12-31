"""Optional, local-only comparisons. Run from source against the bundled Glasshouse fixture."""

from pathlib import Path
import re
from statistics import median
import struct
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify


def run(where, *args, data=None):
    return subprocess.run(args, cwd=where, input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, check=True, timeout=60).stdout


def geometry(where, doc, binary):
    data = bytearray()
    for mesh in doc["meshes"]:
        p, = mesh["primitives"]
        vertices, indices = verify.streams(doc, binary, p)
        data += struct.pack("<II", len(vertices) // 48, len(indices) // 4) + vertices + indices
    exe = where / "geometry"
    source = verify.ROOT / "codec_probe.cpp"
    run(where, "c++", "-O3", "-std=c++17", "-Wall", "-Wextra", "-Werror", source,
        "-lmeshoptimizer", "-ldraco", "-o", exe)
    print(run(where, exe, data=bytes(data)).decode().strip())


def textures(where, doc, binary):
    images = []
    for im in doc["images"]:
        name = im["name"]
        assert name in ("Tiles", "Glaze", "Grout", "Luminous")
        path = where / (name + ".png")
        path.write_bytes(verify.view(doc, binary, im["bufferView"]))
        ktx = path.with_suffix(".ktx2")
        colour = [] if name in ("Tiles", "Luminous") else ["-linear"]
        run(where, "basisu", "-ktx2", "-etc1s", "-q", "180", "-no_multithreading", "-quiet",
            *colour, "-file", path, "-output_file", ktx)
        images.append(ktx)
    size = sum(path.stat().st_size for path in images)
    times, costs, errors = [], [], {}
    for _ in range(8):
        elapsed, transcode = 0, 0
        for path in images:
            start = time.perf_counter_ns()
            log = run(where, "basisu", "-unpack", "-format_only", "1", "-no_ktx", "-no_multithreading", path)
            elapsed += time.perf_counter_ns() - start
            found, = re.findall(rb"format ETC2_RGBA succeeded in ([0-9.]+) ms", log)
            transcode += float(found)
            output = where / (path.stem + "_unpacked_rgba_ETC2_RGBA_face_0_layer_0000.png")
            with Image.open(output) as decoded, Image.open(path.with_suffix(".png")) as original:
                assert original.size == decoded.size == (64, 64)
                diff = ImageChops.difference(decoded.convert("RGBA"), original.convert("RGBA"))
                assert diff.getextrema()[3] == (0, 0)
                rgb = diff.convert("RGB").tobytes()
                error = (sum(rgb) / len(rgb), max(rgb))
                assert errors.setdefault(path.stem, error) == error
            output.unlink()
        costs.append(elapsed / 1e6)
        times.append(transcode)
    print("BasisU ETC1S", size, "bytes, ETC2 RGBA median transcode ms", median(times[1:]),
          "median four processes with PNG output ms", round(median(costs[1:]), 3))
    for name, (mean, peak) in errors.items():
        print(name, "mean absolute RGB error", round(mean, 3), "max", peak)


def reader(where, exe):
    rows = {}
    for level in ("mips", "base"):
        for codec in ("raw", "zlib"):
            path = where / (level + "-" + codec)
            run(where, exe, "build", verify.SOURCE, path, codec, level)
            rows[path] = (run(where, exe, "inspect", path), [])
    for i in range(11):
        for path in (rows if i % 2 else reversed(rows)):
            expected, times = rows[path]
            start = time.perf_counter_ns()
            report = run(where, exe, "inspect", path)
            took = (time.perf_counter_ns() - start) / 1e6
            assert report == expected
            if i >= 2:
                times.append(took)
    for path, (_, times) in rows.items():
        print(path.name, path.stat().st_size, "bytes, median inspect ms", round(median(times), 3))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="scene-codecs-") as tmp:
        base = Path(tmp)
        document, payload = verify.glb(verify.SOURCE.read_bytes())
        geometry(base, document, payload)
        textures(base, document, payload)
        reader(base, Path(sys.argv[1]).resolve(strict=True))
