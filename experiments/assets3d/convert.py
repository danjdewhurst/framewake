"""Strict, build-only Blender GLB profile. No URI resolution or runtime dependencies."""
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import zlib

LIMIT = 512 * 1024
MAGIC = 0x31415746  # FWA1
UNIT = 10000


def check(ok, message):
    if not ok:
        raise ValueError(message)


def only(obj, names):
    check(type(obj) is dict, "expected object")
    extra = obj.keys() - set(names.split())
    check(not extra, f"unsupported fields {sorted(extra)}")


def integer(n, low, high, what):
    check(type(n) is int and low <= n <= high, f"{what} outside {low}..{high}")
    return n


def ref(items, index, what):
    return items[integer(index, 0, len(items)-1, what)]


def array(items, low, high, what):
    check(type(items) is list and low <= len(items) <= high, f"invalid {what} count")
    return items


def vector(v, n, low=-32, high=32):
    array(v, n, n, "vector component")
    check(all(type(x) in (float, int) and low <= x <= high for x in v), "non-finite or out of range vector")
    return v


def unique(pairs):
    result = dict(pairs)
    check(len(pairs) == len(result), "duplicate JSON key")
    return result


def chunks(data):
    check(28 <= len(data) <= LIMIT, "GLB size outside 28..524288")
    check(struct.unpack_from("<4sII", data) == (b"glTF", 2, len(data)), "bad GLB header or length")
    size, tag = struct.unpack_from("<I4s", data, 12)
    end = 20 + size
    check(tag == b"JSON" and size % 4 == 0 and size <= 65536 and end+8 <= len(data), "bad JSON chunk")
    length, tag = struct.unpack_from("<I4s", data, end)
    check(tag == b"BIN\0" and length % 4 == 0 and end+8+length == len(data), "bad BIN chunk")
    doc = json.loads(data[20:end].decode("utf8"), object_pairs_hook=unique,
                     parse_constant=lambda _: check(False, "non-finite JSON number"))
    return doc, data[end+8:]


def texture(data):
    check(data.startswith(b"\x89PNG\r\n\x1a\n"), "PNG signature")
    at = 8
    for kind in (b"IHDR", b"IDAT", b"IEND"):
        check(at+12 <= len(data), "PNG truncated")
        length, tag = struct.unpack_from(">I4s", data, at)
        end = at+8+length
        check(tag == kind and end+4 <= len(data), f"expected one PNG {kind}")
        check(zlib.crc32(data[at+4:end]) == struct.unpack_from(">I", data, end)[0], "PNG CRC")
        payload = data[at+8:end]
        if kind == b"IHDR":
            check(payload == struct.pack(">IIBBBBB", 32, 32, 8, 2, 0, 0, 0), "need RGB8 32x32 PNG")
        elif kind == b"IDAT":
            decoder = zlib.decompressobj()
            raw = decoder.decompress(payload, 32*97+1)
            check(decoder.eof and not decoder.unused_data and len(raw) == 32*97, "PNG data length")
            check(not any(raw[::97]), "PNG needs filter 0")
        else:
            check(not payload and end+4 == len(data), "PNG trailing data")
        at = end+4
    return [int.from_bytes(raw[i:i+3], "little") for y in range(32) for i in range(y*97+1, (y+1)*97, 3)]


def local(node):
    t = vector(node.get("translation", [0]*3), 3)
    s = vector(node.get("scale", [1]*3), 3)
    x, y, z, w = vector(node.get("rotation", [0, 0, 0, 1]), 4, -1, 1)
    check(abs(x*x+y*y+z*z+w*w-1) < .00001 and all(s), "invalid transform")
    r = [[1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)],
         [2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)],
         [2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)]]
    return [[a*b for a, b in zip(row, s)] + [offset] for row, offset in zip(r, t)] + [[0, 0, 0, 1]]


def compensated(values):
    # Python 3.11 and 3.12 sum floats differently. Define Neumaier summation
    # here so the same export packs identically at a half-unit boundary.
    total = correction = 0.0
    for value in values:
        larger, smaller = (total, value) if abs(total) >= abs(value) else (value, total)
        total += value
        correction += (larger - total) + smaller
    return total + correction


def compose(parent, child, handedness):
    world = [[compensated(a*b for a, b in zip(row, col)) for col in zip(*child)] for row in parent]
    q = [round(x*UNIT) for row in world[:3] for x in vector(row, 4)]
    # Reject cancellation in the composed matrix before trusting the packing grid.
    (a,b,c,_), (d,e,f,_), (g,h,i,_), _ = world
    terms = (a*e*i, b*f*g, c*d*h, -c*e*g, -b*d*i, -a*f*h)
    error = 8*sys.float_info.epsilon*compensated(map(abs, terms))
    check(handedness*compensated(terms) > error, "indeterminate world transform")
    a,b,c,_,d,e,f,_,g,h,i,_ = q
    det = a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g)
    check(handedness*det >= 1000000, "singular or reversed quantized transform")
    return world, q


def collision_axis(metres):
    # Match experiments/coordinates, including the bound before rounding.
    check(abs(metres) <= 50, "collision outside 50m")
    units = metres*36000
    whole = int(units)
    if abs(units-whole) < .5:
        return whole
    return whole + (1 if units > 0 else -1)


def collision_box(world, mesh):
    pos, _, _, indices, _ = mesh
    points = [tuple(collision_axis(compensated(x*y for x, y in zip(row, (*p, 1)))) for row in world[:3]) for p in pos]
    lo, hi = tuple(map(min, zip(*points))), tuple(map(max, zip(*points)))
    check(len(set(points)) == 8 and len(indices) == 12 and
          all(all(x in edge for x, edge in zip(p, zip(lo, hi))) for p in points), "collision needs box corners")
    faces = {}
    for tri in indices:
        corners = {points[i] for i in tri}
        axes = [(axis, min(values)) for axis, values in enumerate(zip(*corners)) if min(values) == max(values)]
        check(len(corners) == 3 and len(axes) == 1, "invalid collision triangle")
        faces.setdefault(axes[0], []).append(corners)
    check(len(faces) == 6, "missing collision face")
    for triangles in faces.values():
        common = set.intersection(*triangles)
        check(len(triangles) == 2 and len(common) == 2 and
              sum(min(v) != max(v) for v in zip(*common)) == 2, "collision face needs shared diagonal")
    return [*lo, *hi]


def has_area(a, b, c):
    u = [x-y for x,y in zip(b, a)]
    v = [x-y for x,y in zip(c, a)]
    return any(u[i]*v[i-1] != u[i-1]*v[i] for i in range(3))


def embedded_texture(doc, views):
    image, = array(doc["images"], 1, 1, "image")
    only(image, "bufferView name mimeType")
    tex, = array(doc["textures"], 1, 1, "texture")
    only(tex, "sampler source")
    check(doc.get("samplers") == [{"magFilter": 9728, "minFilter": 9984}],
          "set Image Texture interpolation to Closest in Blender (magFilter 9728, minFilter 9984)")
    integer(tex["sampler"], 0, 0, "texture sampler")
    integer(tex["source"], 0, 0, "texture source")
    check(image["mimeType"] == "image/png", "need one embedded PNG")
    return texture(bytes(ref(views, image["bufferView"], "PNG view")))


def convert(doc, binary):
    only(doc, "asset scene scenes nodes materials meshes textures images samplers accessors bufferViews buffers")
    only(doc["asset"], "version generator")
    check(doc["asset"]["version"] == "2.0", "expected glTF 2.0")
    buf, = array(doc["buffers"], 1, 1, "buffer")
    only(buf, "byteLength")
    length = integer(buf["byteLength"], len(binary)-3, len(binary), "buffer length")
    check(not any(binary[length:]), "nonzero BIN padding")
    views = []
    for view in array(doc["bufferViews"], 1, 65, "bufferView"):
        only(view, "buffer byteOffset byteLength target")
        integer(view["buffer"], 0, 0, "buffer")
        offset = integer(view.get("byteOffset", 0), 0, length, "view offset")
        size = integer(view["byteLength"], 1, length-offset, "view length")
        check(offset % 4 == 0, "unaligned view")
        views.append(memoryview(binary)[offset:offset+size])
    has_texture = any(key in doc for key in ("images", "textures", "samplers"))
    pixels = embedded_texture(doc, views) if has_texture else [0xffffff]*1024
    materials = []
    for mat in array(doc["materials"], 1, 16, "material"):
        only(mat, "name pbrMetallicRoughness")
        pbr = mat.get("pbrMetallicRoughness", {})
        only(pbr, "baseColorFactor baseColorTexture metallicFactor roughnessFactor")
        rgba = vector(pbr.get("baseColorFactor", [1]*4), 4, 0, 1)
        textured = "baseColorTexture" in pbr
        if textured:
            check(has_texture, "missing embedded texture")
            only(pbr["baseColorTexture"], "index")
            integer(pbr["baseColorTexture"]["index"], 0, 0, "base colour texture")
        check(rgba[3] == 1 and (not textured or rgba == [1]*4), "need opaque colour or untinted texture")
        def srgb(c):
            return round(255*(12.92*c if c <= .0031308 else 1.055*c**(1/2.4)-.055))
        materials.append((int.from_bytes(bytes(map(srgb, rgba[:3])), "little"), int(textured)))

    accessors = array(doc["accessors"], 1, 64, "accessor")
    used = set()

    def read(index, kind):
        acc = ref(accessors, index, "accessor")
        used.add(index)
        only(acc, "bufferView type componentType count min max")
        fmt, component, cap = {"SCALAR": ("<3H", 5123, 768), "VEC2": ("<2f", 5126, 256),
                               "VEC3": ("<3f", 5126, 256)}[kind]
        check(acc["type"] == kind and acc["componentType"] == component, f"expected {kind}/{component}")
        count = integer(acc["count"], 1, cap, "accessor count")
        data = ref(views, acc["bufferView"], "accessor view")
        check(len(data) == count*(2 if kind == "SCALAR" else struct.calcsize(fmt)) and
              len(data) % struct.calcsize(fmt) == 0, "accessor length or incomplete triangle")
        return list(struct.iter_unpack(fmt, data))

    meshes = []
    for mesh in array(doc["meshes"], 2, 16, "mesh"):
        only(mesh, "name primitives")
        prim, = array(mesh["primitives"], 1, 1, "primitive")
        only(prim, "attributes indices material mode")
        attrs = prim["attributes"]
        only(attrs, "POSITION NORMAL TEXCOORD_0")
        check(prim.get("mode", 4) == 4, "expected triangles")
        material = ref(materials, prim["material"], "material")
        pos = read(attrs["POSITION"], "VEC3")
        normals = read(attrs["NORMAL"], "VEC3")
        if "TEXCOORD_0" in attrs:
            uv = read(attrs["TEXCOORD_0"], "VEC2")
        else:
            check(not material[1], "textured mesh needs TEXCOORD_0")
            uv = [(0, 0)]*len(pos)
        indices = read(prim["indices"], "SCALAR")
        check(len(pos) == len(normals) == len(uv), "attribute count mismatch")
        for p, n, t in zip(pos, normals, uv):
            check(all(-16 <= x <= 16 for x in p) and all(0 <= x <= 1 for x in t)
                  and all(-1 <= x <= 1 for x in n) and abs(compensated(x*x for x in n)-1) < .001, "invalid position, UV or normal")
        check(all(max(tri) < len(pos) and len(set(tri)) == 3 for tri in indices), "invalid triangle index")
        # Every finite float32 is a multiple of 2^-149. Use that grid for exact cross products.
        source = [tuple(int(x*(1 << 149)) for x in p) for p in pos]
        quantized = [tuple(round(x*UNIT) for x in p) for p in pos]
        for a,b,c in indices:
            check(has_area(source[a], source[b], source[c]), "degenerate source triangle")
            check(has_area(quantized[a], quantized[b], quantized[c]), "collapsed triangle")
        meshes.append((pos, normals, uv, indices, material))
    check(len(used) == len(accessors), "unused accessor")

    scene, = array(doc["scenes"], 1, 1, "scene")
    only(scene, "name nodes")
    integer(doc["scene"], 0, 0, "scene")
    nodes = array(doc["nodes"], 2, 64, "node")
    visited, ids, draws, boxes = set(), set(), [], []

    def walk(index, parent, handedness=1):
        node = ref(nodes, index, "node")
        check(index not in visited, "cycle or repeated parent")
        visited.add(index)
        only(node, "name extras children mesh translation scale rotation")
        check("extras" in node, f"node {index} needs a custom fw_id. Export custom properties")
        extras = node["extras"]
        only(extras, "fw_id collision")
        identity = integer(extras.get("fw_id"), 1, 2147483647, f"node {index} fw_id")
        check(identity not in ids, f"node {index} repeats fw_id {identity}")
        ids.add(identity)
        child_matrix = local(node)
        # Rotations preserve orientation. Each negative scale axis reverses it.
        for scale in node.get("scale", ()):
            if scale < 0:
                handedness = -handedness
        world, q = compose(parent, child_matrix, handedness)
        if "collision" in extras:
            check(extras["collision"] is True, "collision must be true when present")
            boxes.append([identity, *collision_box(world, ref(meshes, node["mesh"], "collision mesh"))])
        elif "mesh" in node:
            ref(meshes, node["mesh"], "visual mesh")
            draws.append((identity, node["mesh"], q))
        else:
            check(node.get("children"), "missing geometry")
        for child in array(node.get("children", []), 0, 64, "child"):
            walk(child, world, handedness)

    for root in array(scene["nodes"], 1, 64, "root"):
        walk(root, local({}))
    check(len(visited) == len(nodes), "every node must belong to the scene")
    check(len(boxes) == 1, "mark one support box with collision=true")
    check(draws, "expected at least one visible mesh")
    check(sum(len(meshes[index][3]) for _, index, _ in draws) <= 256, "over 256 submitted triangles")
    words = [MAGIC, 0, *boxes[0], len(draws), len({d[1] for d in draws}), *pixels]
    offsets, geometry = {}, []
    for identity, index, q in sorted(draws):
        if index not in offsets:
            offsets[index] = 1035 + 14*len(draws) + len(geometry)
            pos, normals, uv, indices, material = meshes[index]
            geometry.extend([len(pos), 3*len(indices), *material])
            for p, n, t in zip(pos, normals, uv):
                geometry.extend(round(x*UNIT) for x in p+n+t)
            geometry.extend(i for tri in indices for i in tri)
        words.extend([identity, offsets[index], *q])
    words.extend(geometry)
    words[1] = len(words)
    return struct.pack(f"<{len(words)}i", *words)


def describe(source, doc, packed):
    # The GLB reader and the runtime probes do not need the digest library.
    import hashlib

    def stamp(data):
        return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    # Report what survived quantization and instancing, including repeated draws.
    words = struct.unpack(f"<{len(packed)//4}i", packed)
    draws = range(1035, 1035+14*words[9], 14)
    offsets = [words[i+1] for i in draws]
    return {
        "source": stamp(source), "pack": stamp(packed), "format": "FWA1",
        "node_ids": sorted(n["extras"]["fw_id"] for n in doc["nodes"]),
        "draw_ids": [words[i] for i in draws],
        "meshes": words[10], "vertices": sum(words[i] for i in set(offsets)),
        "submitted_triangles": sum(words[i+1]//3 for i in offsets),
        "textured_draws": sum(words[i+3] for i in offsets),
        "collision": {"id": words[2], "units_per_metre": 36000,
                      "min": words[3:6], "max": words[6:9]},
    }


def publish(target, candidate):
    # Close the complete sibling before replacing the old file, even on a short write.
    stream = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
    path = Path(stream.name)
    try:
        with stream:
            check(stream.write(candidate) == len(candidate), "short write")
        path.replace(target)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def build(source, target=None):
    check(source.is_file(), "expected a regular GLB file")
    if target is not None:
        # Python 3.11 can resolve "regular-file/.." even though the OS
        # rejects it. Check the unmodified path before resolving links.
        check(target.parent.is_dir(), "output parent must be an existing directory")
        # tempfile normalizes ".." lexically. Follow parent links first so
        # staging and publication use the same directory and filesystem.
        target = target.parent.resolve(strict=True) / target.name
        check(not target.is_symlink(), "output cannot be a symbolic link")
        if target.exists():
            check(target.is_file(), "expected a regular output file")
            check(not source.samefile(target), "output aliases the input GLB")
    with source.open("rb") as stream:
        raw = stream.read(LIMIT+1)
    doc, binary = chunks(raw)
    candidate = convert(doc, binary)
    report = describe(raw, doc, candidate)
    if target is not None:
        publish(target, candidate)
    return report


def main(args):
    usage = "Usage: convert.py check SOURCE.glb | build SOURCE.glb OUTPUT.pack | SOURCE.glb OUTPUT.pack"
    if args in (["-h"], ["--help"]):
        print(usage)
        return
    command = args[0] if args and args[0] in ("check", "build") else None
    paths = args[1:] if command else args
    if len(paths) != (1 if command == "check" else 2):
        sys.exit(usage)
    # Path("file/") and Path("file/.") would both silently become Path("file").
    for path in paths:
        if os.path.basename(path) in ("", ".", ".."):
            sys.exit(f"Expected a file path: {path!r}")
    try:
        report = build(*map(Path, paths))
    except KeyError as error:
        sys.exit(f"Cannot convert {paths[0]}: missing field {error}")
    except (ValueError, TypeError, RuntimeError, zlib.error, OSError) as error:
        sys.exit(f"Cannot convert {paths[0]}: {error}")
    if command:
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
