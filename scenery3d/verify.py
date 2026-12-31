"""Compare the published pack and runtime with Blender and independent byte readers."""

import copy
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "glasshouse.glb"
BLENDER = json.loads((ROOT / "blender.json").read_bytes())


def glb(blob):
    n, = struct.unpack_from("<I", blob, 12)
    return json.loads(blob[20:20 + n]), blob[28 + n:]


def encode(doc, blob, prefix=b""):
    data = json.dumps(doc, separators=(",", ":")).encode()
    if prefix:
        data = b"{" + prefix + b"," + data[1:]
    data += b" " * (-len(data) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28 + len(data) + len(blob), len(data), b"JSON")
            + data + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def permute(doc):
    # Reverse every reference table without changing the tree.
    new = copy.deepcopy(doc)

    def flip(obj, key, table):
        if key in obj:
            obj[key] = len(doc[table]) - 1 - obj[key]

    for row in new["nodes"] + new["scenes"]:
        for name in ("nodes", "children"):
            if name in row:
                row[name] = [len(doc["nodes"]) - 1 - k for k in row[name]]
        flip(row, "mesh", "meshes")
    for mesh in new["meshes"]:
        for p in mesh["primitives"]:
            flip(p, "indices", "accessors")
            flip(p, "material", "materials")
            for name in p["attributes"]:
                flip(p["attributes"], name, "accessors")
    for mat in new["materials"]:
        for row in [mat, mat["pbrMetallicRoughness"]]:
            for key in row:
                if key.endswith("Texture"):
                    flip(row[key], "index", "textures")
    for t in new["textures"]:
        flip(t, "source", "images")
    for a in new["accessors"] + new["images"]:
        flip(a, "bufferView", "bufferViews")
    for name in ("nodes", "meshes", "materials", "textures", "images", "accessors", "bufferViews"):
        new[name].reverse()
    return new


def view(doc, blob, i):
    v = doc["bufferViews"][i]
    start = v.get("byteOffset", 0)
    return blob[start:start + v["byteLength"]]


def streams(doc, binary, primitive):
    def values(index):
        a = doc["accessors"][index]
        width = {"VEC3": 3, "VEC4": 4, "VEC2": 2, "SCALAR": 1}[a["type"]]
        code = {5126: "f", 5125: "I", 5123: "H", 5121: "B"}[a["componentType"]]
        return list(struct.iter_unpack("<" + str(width) + code, view(doc, binary, a["bufferView"])))

    attrs = [values(primitive["attributes"][name]) for name in ("POSITION", "NORMAL", "TEXCOORD_0", "TANGENT")]
    vertices = b"".join(struct.pack("<12f", *p, *n, *uv, *t) for p, n, uv, t in zip(*attrs, strict=True))
    indices = b"".join(struct.pack("<I", k) for k, in values(primitive["indices"]))
    return vertices, indices


def pixel(name, x, y):
    if name == "Glaze":
        return 255, 64 + y * 2, x * 2, 255
    if name == "Grout":
        return 128 + 20 * (x % 16 == 0), 128, 254, 255
    if name == "Luminous":
        return 251, 142 + y, 31 + x, 255
    assert name == "Tiles"
    if x % 16 == 0 or y % 16 == 0:
        return 22, 51, 61, 255
    return (52, 98, 102, 255) if (x // 16 + y // 16) % 2 else (65, 126, 125, 255)


def average(name, rows):
    def decode(x):
        return x / 12.92 if x <= 0.04045 else ((x + .055) / 1.055) ** 2.4

    def encode_channel(x):
        return x * 12.92 if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055

    cols = list(zip(*rows))
    rgb = [sum(c) / 1020 for c in cols[:3]]
    if name == "Grout":
        direction = [2 * x - 1 for x in rgb]
        rgb = [.5 + .5 * x / math.hypot(*direction) for x in direction]
    elif name != "Glaze":
        rgb = [encode_channel(sum(decode(c / 255) for c in col) / 4) for col in cols[:3]]
    return tuple(int(x * 255 + .5) for x in rgb) + (255,)


def reference(name, mips):
    n = 64
    level = [[pixel(name, x, y) for x in range(n)] for y in range(n)]
    data = bytearray()
    while True:
        for row in level:
            for px in row:
                data.extend(px)
        if not mips or n == 1:
            return bytes(data)
        level = [[average(name, [row[i] for row in level[y:y+2] for i in (x, x+1)])
                  for x in range(0, n, 2)] for y in range(0, n, 2)]
        n //= 2


def read_pack(data, doc, binary, compressed, mips):
    assert struct.unpack_from("<I", data, len(data) - 4)[0] == zlib.crc32(data[:-4])
    magic, flags, size, n, reserved = struct.unpack_from("<4s4I", data)
    assert (magic, flags, size, reserved) == (b"FWS2", 2 * compressed + mips, len(binary), 0)
    assert json.loads(data[20:20+n]) == doc
    images = {im["bufferView"]: im["name"] for im in doc["images"]}
    offset = 20 + n
    by_name = {}
    for i in range(len(doc["bufferViews"])):
        count, = struct.unpack_from("<I", data, offset)
        payload = data[offset+4:offset+4+count]
        offset += 4 + count
        if i not in images:
            assert payload == view(doc, binary, i)
            continue
        assert struct.unpack_from("<II", payload) == (64, 64)
        rgba = zlib.decompress(payload[8:]) if compressed else payload[8:]
        name = images[i]
        assert rgba == reference(name, mips), name
        by_name[name] = zlib.crc32(rgba)
    assert offset == len(data) - 4
    return by_name


def match(doc, binary, report, capture, textures):
    assert report["source"] == "Glasshouse · original meshes and textures"
    assert report["licence"] == "MIT" and report["credit"] == "Framewake contributors"
    assert report["key"]["project"] == 720 and report["key"]["id"] == 9000
    assert report["key"]["revision"] > 0
    assert [report[k] for k in ("nodes", "draws", "meshes", "primitives", "materials", "textures",
                                "vertices", "stored", "triangles")] == [258, 201, 6, 6, 6, 4, 1296, 1244, 39916]
    assert capture["vertices"] == 3 * report["triangles"] and capture["hit"] == 2
    assert {str(n["id"]) for n in capture["nodes"]} == BLENDER["objects"].keys()
    for n in capture["nodes"]:
        ref = BLENDER["objects"][str(n["id"])]
        assert (n["parent"], n["mesh"]) == (ref["parent"], ref["mesh"])
        assert max(abs(x-y) for x, y in zip(n["columns"], ref["columns"], strict=True)) < 1e-6
    for name, row in zip(["min", "max"], BLENDER["bounds"]):
        assert all(abs(report["bounds"][name][k] - v) < 1e-6 for k, v in zip("xyz", row))
    shapes = []
    for m in doc["meshes"]:
        for p in m["primitives"]:
            v, i = streams(doc, binary, p)
            mat = doc["materials"][p["material"]]
            shapes.append(dict(mesh=m["extras"]["fw_id"], material=mat["extras"]["fw_id"], crc=zlib.crc32(v+i)))
    assert capture["shapes"] == shapes
    for m, paint in zip(doc["materials"], capture["paints"], strict=True):
        assert paint["material"] == m["extras"]["fw_id"] and paint["double_sided"] == m["doubleSided"]
        p = m["pbrMetallicRoughness"]
        factors = p.get("baseColorFactor", [1]*4) + [p.get("metallicFactor", 1), p.get("roughnessFactor", 1),
                                                    m.get("normalTexture", {}).get("scale", 1),
                                                    m.get("occlusionTexture", {}).get("strength", 1)]
        assert paint["base"] == factors and paint["emission"] == m.get("emissiveFactor", [0]*3)
        maps = []
        for obj, key in [(p, "baseColor"), (m, "normal"), (p, "metallicRoughness"), (m, "emissive"), (m, "occlusion")]:
            if key + "Texture" in obj:
                image = doc["textures"][obj[key + "Texture"]["index"]]["source"]
                maps.append(textures[doc["images"][image]["name"]])
            else:
                maps.append(0)
        assert paint["maps"] == maps, paint


def run(*args, reject=False):
    r = subprocess.run(args, capture_output=True, timeout=25)
    if reject:
        assert r.returncode == 1 and r.stderr and not r.stdout, (args, r.returncode, r.stderr[:250])
        return None
    assert r.returncode == 0 and not r.stderr, (args, r.returncode, r.stderr[:250])
    return json.loads(r.stdout)


def png(width, height, pixel=b"\x00\x00\x00"):
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = zlib.compress((b"\x00" + pixel * width) * height)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", rows) + chunk(b"IEND", b"")


def rejected(tool, folder, active, doc, binary):
    saved = active.read_bytes()
    candidate = folder / "bad.glb"
    tests = 0

    def refuse(data):
        nonlocal tests
        candidate.write_bytes(data)
        run(tool, "build", candidate, active, reject=True)
        assert active.read_bytes() == saved
        tests += 1

    refuse(SOURCE.read_bytes()[:-1])
    refuse(encode(doc, binary, b'"scene":0'))
    for extension in ("KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_texture_basisu"):
        refuse(encode(dict(doc, extensionsRequired=[extension], extensionsUsed=[extension]), binary))
    for prop, value in [("fw_licence", ""), ("fw_source", " "), ("fw_credit", "one\ntwo"),
                        ("fw_id", 9999), ("fw_project", 721)]:
        changed = copy.deepcopy(doc)
        changed["scenes"][0]["extras"][prop] = value
        refuse(encode(changed, binary))
    for path, key, value in [
        (["nodes", 0, "extras"], "fw_id", doc["nodes"][1]["extras"]["fw_id"]),
        (["nodes", 0], "children", doc["scenes"][0]["nodes"]), (["nodes", 1], "children", [0]),
        (["nodes", 0], "scale", [0, 1, 1]), (["nodes", 0], "rotation", [0, 0, 0, 2]),
        (["nodes", 0], "mesh", -1), (["nodes", 0], "mesh", 6),
        (["nodes", 0], "skin", 1), (["nodes", 0], "matrix", [0] * 16),
        (["buffers", 0], "uri", "external.bin"), (["bufferViews", 1], "byteOffset", 0),
        (["bufferViews", 2], "byteStride", 8), (["bufferViews", 0], "target", 34963),
        (["accessors", 0], "count", 2**31), (["accessors", 0], "min", [0, 0, 0]),
        (["accessors", 1], "normalized", True), (["accessors", 3], "type", "VEC3"),
        (["meshes", 0, "primitives", 0], "mode", 1),
        (["meshes", 0, "extras"], "fw_id", doc["meshes"][1]["extras"]["fw_id"]),
        (["materials", 0, "extras"], "fw_id", doc["materials"][1]["extras"]["fw_id"]),
        (["materials", 0], "alphaMode", "BLEND"), (["materials", 0], "normalTexture", {"index": 0}),
        (["materials", 0, "pbrMetallicRoughness"], "roughnessFactor", 1.01),
        (["samplers", 0], "wrapT", 33071), (["textures", 0], "sampler", -1),
        (["images", 0], "mimeType", "image/jpeg"), (["images", 0], "uri", "sky.png"),
    ]:
        changed = copy.deepcopy(doc)
        target = changed
        for k in path:
            target = target[k]
        target[key] = value
        refuse(encode(changed, binary))
    for accessor, fmt, value in [(0, "<f", math.inf), (1, "<3f", (0, 0, 0)), (2, "<f", math.nan),
                                  (3, "<4f", (1, 0, 0, 0)), (4, "<H", 65535), (4, "<3H", (2, 2, 2))]:
        changed = bytearray(binary)
        pos = doc["bufferViews"][doc["accessors"][accessor]["bufferView"]]["byteOffset"]
        struct.pack_into(fmt, changed, pos, *(value if isinstance(value, tuple) else (value,)))
        refuse(encode(doc, changed))
    # A flat JSON list can encode a deep tree. Visit the boundary once,
    # then refuse one extra edge before touching the published scene.
    def chain(depth):
        changed = copy.deepcopy(doc)
        first = len(changed["nodes"])
        changed["scenes"][0]["nodes"].append(first)
        for i in range(depth):
            node = {"extras": {"fw_id": 10000 + i}}
            if i + 1 < depth:
                node["children"] = [first + i + 1]
            else:
                node["mesh"] = 0
            changed["nodes"].append(node)
        return encode(changed, binary)

    candidate.write_bytes(chain(64))
    assert run(tool, "check", candidate)["nodes"] == len(doc["nodes"]) + 64
    refuse(chain(65))
    # Increase the primitive count shared by all 88 pillar instances,
    # then add single floor draws to isolate the per-instance budget.
    changed = copy.deepcopy(doc)
    changed["meshes"][0]["primitives"] *= 184
    changed["meshes"][5]["primitives"] *= 80
    candidate.write_bytes(encode(changed, binary))
    assert run(tool, "check", candidate)["draws"] == 16384
    changed["meshes"][5]["primitives"].append(changed["meshes"][5]["primitives"][0])
    refuse(encode(changed, binary))

    def textured(last_width):
        changed = copy.deepcopy(doc)
        data = bytearray(binary)
        for i, image in enumerate(changed["images"]):
            width = last_width if i == 3 else 1024
            raw = png(width, 1024)
            changed["bufferViews"][image["bufferView"]].update(byteOffset=len(data), byteLength=len(raw))
            data.extend(raw)
            data.extend(bytes(-len(data) % 4))
        changed["buffers"][0]["byteLength"] = len(data)
        return encode(changed, data)

    candidate.write_bytes(textured(1024))
    assert run(tool, "check", candidate, "raw", "base")["rgba_bytes"] == 4 * 4194304
    refuse(textured(2048))
    # A shallow graph with one small repeated resource can still exceed the triangle budget.
    def crowded(count, mesh=4):
        changed = copy.deepcopy(doc)
        for k in range(count):
            changed["scenes"][0]["nodes"].append(len(changed["nodes"]))
            changed["nodes"].append({"extras": {"fw_id": 10000 + k}, "mesh": mesh})
        return encode(changed, binary)

    repeats = (2_000_000 - 39916) // 960
    candidate.write_bytes(crowded(repeats))
    assert run(tool, "check", candidate)["triangles"] == 39916 + 960 * repeats
    refuse(crowded(repeats + 1))
    # Use the small pillar mesh to isolate node capacity from triangle count.
    candidate.write_bytes(crowded(4096 - len(doc["nodes"]), 0))
    assert run(tool, "check", candidate)["nodes"] == 4096
    refuse(crowded(4097 - len(doc["nodes"]), 0))
    changed = copy.deepcopy(doc)
    changed["meshes"][4]["primitives"] *= 300
    refuse(encode(changed, binary))
    with candidate.open("wb") as stream:
        stream.truncate(33554433)
    run(tool, "build", candidate, active, reject=True)
    assert active.read_bytes() == saved
    # Corruptions with fresh checksums must still fail semantic validation.
    bad_pack = folder / "damaged.fws"
    broken = bytearray(saved[:-4])
    n, = struct.unpack_from("<I", broken, 12)
    offset = n + 20
    image = doc["images"][0]["bufferView"]
    for _ in range(image):
        offset += struct.unpack_from("<I", broken, offset)[0] + 4
    for pos, val in [(4, 9), (20+n, 0xffffffff), (24+n, 0x7fc00000),
                     (offset+4, 4096), (offset+8, 1), (offset+12, 0)]:
        b = broken.copy()
        struct.pack_into("<I", b, pos, val)
        bad_pack.write_bytes(b + struct.pack("<I", zlib.crc32(b)))
        run(tool, "restore", bad_pack, active, reject=True)
        assert active.read_bytes() == saved
        tests += 1
    bad_pack.write_bytes(saved[:-2])
    run(tool, "restore", bad_pack, active, reject=True)
    run(tool, "build", SOURCE, bad_pack, reject=True)
    assert bad_pack.read_bytes() == saved[:-2]
    for dest in (folder / "alias", folder / "link", folder / "directory"):
        if dest.name == "alias":
            dest.hardlink_to(candidate)
        elif dest.name == "link":
            dest.symlink_to(active)
        else:
            dest.mkdir()
        run(tool, "build", SOURCE, dest, reject=True)
    local = folder / "source.glb"
    local.write_bytes(SOURCE.read_bytes())
    twin = folder / "hardlink"
    twin.hardlink_to(local)
    for dest in (local, twin):
        run(tool, "build", local, dest, reject=True)
        assert local.read_bytes() == SOURCE.read_bytes()
    run(tool, "restore", active, active, reject=True)
    run(tool, "build", SOURCE, os.fsencode(folder) + b"/bad-\xff", reject=True)
    assert not (folder / "bad-\ufffd").exists()
    # A failed backup write must leave both files intact.
    moved = folder / "redirect"
    summary = run(tool, "build", SOURCE, moved)
    assert summary["publication"]["state"] == "created"
    run(tool, "build", SOURCE, moved, "raw")
    backup = next(folder.glob("redirect.previous.*"))
    moved.write_bytes(saved)
    backup.write_bytes(b"preexisting")
    run(tool, "build", SOURCE, moved, "raw", reject=True)
    assert backup.read_bytes() == b"preexisting" and moved.read_bytes() == saved
    backup.unlink()
    backup.hardlink_to(moved)
    run(tool, "build", SOURCE, moved, "raw", reject=True)
    assert backup.read_bytes() == moved.read_bytes() == saved
    assert active.read_bytes() == saved
    print(tests, "invalid inputs and semantic mutations refused. Size, path and backup failures preserved bytes.")


def main(tool, probe, folder):
    doc, binary = glb(SOURCE.read_bytes())
    active = folder / "glass.fws"
    for compression in ("raw", "zlib"):
        for levels in ("base", "mips"):
            settings = (compression, levels)
            result = run(tool, "build", SOURCE, active, *settings)
            report = result["scene"]
            saved = active.read_bytes()
            assert run(tool, "check", SOURCE, *settings) == run(tool, "inspect", active) == report
            assert run(tool, "build", SOURCE, active, *settings)["publication"]["state"] == "unchanged"
            assert saved == active.read_bytes()
            textures = read_pack(saved, doc, binary, compression == "zlib", levels == "mips")
            match(doc, binary, report, run(probe, active), textures)
            print(*settings, len(saved), "bytes,", report["rgba_bytes"], "decoded texture bytes")
    # The exporter chose unsigned shorts. Rewrite the first index block
    # without changing a triangle and verify both other glTF widths.
    for code, kind in (("B", 5121), ("I", 5125)):
        changed = copy.deepcopy(doc)
        accessor = changed["accessors"][changed["meshes"][0]["primitives"][0]["indices"]]
        assert accessor["componentType"] == 5123
        accessor["componentType"] = kind
        block = changed["bufferViews"][accessor["bufferView"]]
        start = block["byteOffset"]
        end = start + block["byteLength"]
        values = struct.unpack(f"<{accessor['count']}H", binary[start:end])
        current = bytearray(binary)
        current[start:end] = struct.pack(f"<{len(values)}{code}", *values)
        delta = len(current) - len(binary)
        assert delta % 4 == 0
        block["byteLength"] += delta
        for v in changed["bufferViews"]:
            if v.get("byteOffset", 0) >= end:
                v["byteOffset"] += delta
        changed["buffers"][0]["byteLength"] = len(current)
        alternate = folder / f"{code}.glb"
        dest = folder / f"{code}.fws"
        alternate.write_bytes(encode(changed, current))
        summary = run(tool, "build", alternate, dest)["scene"]
        match(changed, current, summary, run(probe, dest), read_pack(dest.read_bytes(), changed, current, True, True))
        struct.pack_into("<" + code, current, start, (1 << (8 * struct.calcsize(code))) - 1)
        alternate.write_bytes(encode(changed, current))
        run(tool, "check", alternate, reject=True)
    print("Unsigned byte, short and int indices matched the independent mesh reader.")
    # The occlusion channel may share an image with metallic-roughness.
    mapped = copy.deepcopy(doc)
    surface = next(m for m in mapped["materials"] if "normalTexture" in m)
    surface["normalTexture"]["scale"] = 0.375
    metal = surface["pbrMetallicRoughness"]["metallicRoughnessTexture"]["index"]
    surface["occlusionTexture"] = {"index": metal, "strength": 0.625}
    alternate = folder / "combined.glb"
    dest = folder / "combined.fws"
    alternate.write_bytes(encode(mapped, binary))
    combined_report = run(tool, "build", alternate, dest)["scene"]
    match(mapped, binary, combined_report, run(probe, dest), read_pack(dest.read_bytes(), mapped, binary, True, True))
    # Exercise a distinct occlusion image with known RGBA bytes.
    raw = png(1, 1, bytes([83, 0, 0]))
    surface["occlusionTexture"]["index"] = len(mapped["textures"])
    mapped["textures"].append({"source": len(mapped["images"])})
    mapped["images"].append({"mimeType": "image/png", "bufferView": len(mapped["bufferViews"])})
    mapped["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(raw)})
    extra = binary + raw + bytes(-len(raw) % 4)
    mapped["buffers"][0]["byteLength"] = len(extra)
    alternate.write_bytes(encode(mapped, extra))
    assert run(tool, "build", alternate, dest)["scene"]["textures"] == 5
    paint = next(m for m in run(probe, dest)["paints"] if m["material"] == 101)
    assert paint["maps"][4] == zlib.crc32(bytes([83, 0, 0, 255])) != paint["maps"][2]
    for key, prop, value in [("normalTexture", "scale", 16.01), ("occlusionTexture", "strength", 1.01)]:
        previous = surface[key][prop]
        surface[key][prop] = value
        alternate.write_bytes(encode(mapped, extra))
        run(tool, "check", alternate, reject=True)
        surface[key][prop] = previous
    reverse = permute(doc)
    alternate = folder / "reordered.glb"
    alternate.write_bytes(encode(reverse, binary))
    change = run(tool, "build", alternate, active)
    assert change["publication"]["state"] == "updated"
    assert change["scene"]["key"]["revision"] != report["key"]["revision"]
    match(reverse, binary, change["scene"], run(probe, active), read_pack(active.read_bytes(), reverse, binary, True, True))
    backup = Path(change["publication"]["backup"])
    assert backup.read_bytes() == saved
    assert run(tool, "restore", backup, active)["scene"] == report
    assert active.read_bytes() == saved
    rejected(tool, folder, active, doc, binary)
    print("Blender transforms, geometry, materials, mip bytes, reorder, shared rendering, picking and restore passed.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="glasshouse-") as d:
        main(*sys.argv[1:], Path(d))
