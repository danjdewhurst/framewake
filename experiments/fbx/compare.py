"""Measure how far two readings of one model are apart. Each side is a GLB, or the JSON of `fbx dump`.

Used by verify.py. It reads the GLB by itself, without an importer of Framewake or Blender.
"""

from bisect import bisect_right
import json
from math import sqrt
import struct

KINDS = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Model:
    """World places in metres, with Y up. `corners` has lists of place, side and texture place for each object."""

    def __init__(self):
        self.corners, self.triangles, self.materials, self.clips, self.joints = {}, {}, {}, {}, []


def times(a, b):
    return [sum(a[4 * r + k] * b[4 * k + c] for k in range(4)) for r in range(4) for c in range(4)]


def point(m, p, w=1):
    return [m[4 * r] * p[0] + m[4 * r + 1] * p[1] + m[4 * r + 2] * p[2] + m[4 * r + 3] * w for r in range(3)]


def unit(v):
    length = sqrt(sum(x * x for x in v)) or 1
    return [x / length for x in v]


def placed(t, q, s):
    x, y, z, w = unit(q)
    turn = [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
            2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
            2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]
    return [turn[0] * s[0], turn[1] * s[1], turn[2] * s[2], t[0], turn[3] * s[0], turn[4] * s[1], turn[5] * s[2], t[1],
            turn[6] * s[0], turn[7] * s[1], turn[8] * s[2], t[2], 0, 0, 0, 1]


def glb(path):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc, start = json.loads(data[20:20 + size]), 28 + size

    def rows(i):
        a = doc["accessors"][i]
        view, width = doc["bufferViews"][a["bufferView"]], WIDTHS[a["type"]]
        flat = struct.unpack_from(f"<{width * a['count']}{KINDS[a['componentType']]}", data, start + view.get("byteOffset", 0) + a.get("byteOffset", 0))
        return [flat[k:k + width] for k in range(0, len(flat), width)]

    nodes = doc["nodes"]
    above = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}

    def worlds(moved):
        done = {}

        def world(i):
            if i not in done:
                n, m = nodes[i], moved.get(i, {})
                here = placed(m.get("translation", n.get("translation", (0, 0, 0))), m.get("rotation", n.get("rotation", (0, 0, 0, 1))), m.get("scale", n.get("scale", (1, 1, 1))))
                done[i] = times(world(above[i]), here) if i in above else here
            return done[i]
        return [world(i) for i in range(len(nodes))]

    model, still = Model(), worlds({})
    for m in doc["materials"]:
        p = m.get("pbrMetallicRoughness", {})
        model.materials[m["name"]] = {"colour": p.get("baseColorFactor", [1, 1, 1])[:3], "metal": p.get("metallicFactor", 1), "rough": p.get("roughnessFactor", 1),
                                      "maps": sorted([k for k in ("normalTexture", "occlusionTexture", "emissiveTexture") if k in m] + [k for k in ("baseColorTexture", "metallicRoughnessTexture") if k in p])}
    skinned = []
    for i, n in enumerate(nodes):
        if "mesh" not in n:
            continue
        skin = doc["skins"][n["skin"]] if "skin" in n else None
        world = still[i]
        sides = list(map(list, zip(*[iter([0] * 9)] * 3)))
        # A side turns with the inverse of the matrix. Here the cofactors do the same.
        m = world
        for r in range(3):
            for c in range(3):
                a, b, p, q = (r + 1) % 3, (r + 2) % 3, (c + 1) % 3, (c + 2) % 3
                sides[r][c] = m[4 * a + p] * m[4 * b + q] - m[4 * a + q] * m[4 * b + p]
        out, count = [], 0
        for part in doc["meshes"][n["mesh"]]["primitives"]:
            at = part["attributes"]
            places, normals = rows(at["POSITION"]), rows(at["NORMAL"])
            maps = rows(at["TEXCOORD_0"]) if "TEXCOORD_0" in at else [(0, 1)] * len(places)
            order = [r[0] for r in rows(part["indices"])]
            count += len(order) // 3
            for k in order:
                side = unit([sum(sides[r][c] * normals[k][c] for c in range(3)) for r in range(3)])
                out.append((places[k] if skin else point(world, places[k]), normals[k] if skin else side, (maps[k][0], 1 - maps[k][1]), doc["materials"][part["material"]]["name"]))
            if skin:
                skinned.append((n["skin"], places, rows(at["JOINTS_0"]), rows(at["WEIGHTS_0"])))
        model.corners[n["name"]], model.triangles[n["name"]] = out, count
    if not doc.get("skins"):
        return model
    skin = doc["skins"][0]
    model.joints = [nodes[j]["name"] for j in skin["joints"]]
    binds = [[m[4 * c + r] for r in range(4) for c in range(4)] for m in rows(skin["inverseBindMatrices"])]
    for clip in doc["animations"]:
        tracks = []
        for c in clip["channels"]:
            if c["target"]["path"] != "weights":
                s = clip["samplers"][c["sampler"]]
                tracks.append((c["target"]["node"], c["target"]["path"], [r[0] for r in rows(s["input"])], rows(s["output"]), s.get("interpolation")))
        last = round(60 * max(t[2][-1] for t in tracks))
        places, poses = [], {}
        for tick in range(last + 1):
            moved = {}
            for node, what, at, values, kind in tracks:
                now = tick / 60
                k = min(max(bisect_right(at, now + 1e-5) - 1, 0), len(at) - 1)
                value = values[k]
                if kind != "STEP" and k + 1 < len(at) and now > at[k]:
                    share, other = (now - at[k]) / (at[k + 1] - at[k]), values[k + 1]
                    if what == "rotation" and sum(a * b for a, b in zip(value, other)) < 0:
                        other = [-x for x in other]
                    value = [a + (b - a) * share for a, b in zip(value, other)]
                moved.setdefault(node, {})[what] = value
            world = worlds(moved)
            places.append({nodes[j]["name"]: [world[j][3], world[j][7], world[j][11]] for j in skin["joints"]})
            if tick in (0, last // 2, last):
                mixed = [times(world[j], b) for j, b in zip(skin["joints"], binds)]
                poses[tick] = [[sum(w * v[k] for w, v in blend) for k in range(3)] for _, where, joints, weights in skinned for blend in
                               [[(w, point(mixed[j], p)) for j, w in zip(js, ws) if w] for p, js, ws in zip(where, joints, weights)]]
        model.clips[clip["name"]] = (places, poses)
    return model


def dump(text, scale=1):
    doc, model = json.loads(text), Model()
    for m in doc["materials"]:
        model.materials[m["name"]] = {"colour": m["colour"], "metal": m["metal"], "rough": m["rough"], "maps": sorted(t["use_for"] for t in m["textures"])}
    for m in doc["meshes"]:
        flat, name = m["corners"], doc["things"][m["thing"]]["name"]
        rows = [flat[k:k + 8] for k in range(0, len(flat), 8)]
        model.corners[name] = [([scale * x for x in r[:3]], r[3:6], r[6:8], None) for r in rows]
        model.triangles[name] = m["triangles"]
    model.joints, wide = doc["joints"], 3 * len(doc["joints"])
    for c in doc["clips"]:
        flat = [scale * x for x in c["joints"]]
        places = [{name: flat[t * wide + 3 * k:t * wide + 3 * k + 3] for k, name in enumerate(doc["joints"])} for t in range(c["ticks"] + 1)]
        poses = {p["tick"]: [[scale * x for x in p["points"][k:k + 3]] for k in range(0, len(p["points"]), 3)] for p in c["poses"]}
        model.clips[c["name"].split("|")[-1]] = (places, poses)
    return model


def far(a, b):
    return sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


class Near:
    """Find the nearest place in a list. Two places that fit are less than one cell apart."""

    def __init__(self, places, cell=.004):
        self.cell, self.at, self.grid = cell, places, {}
        for i, p in enumerate(places):
            self.grid.setdefault(tuple(int(x // cell) for x in p), []).append(i)

    def __call__(self, p):
        x, y, z = (int(v // self.cell) for v in p)
        return [i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1) for i in self.grid.get((x + dx, y + dy, z + dz), [])]


def gap(a, b):
    """The largest distance from a place in one list to the nearest one in the other, both ways."""
    worst = 0
    for these, those in ((a, b), (b, a)):
        near = Near(those)
        for p in {tuple(round(x, 7) for x in p) for p in these}:
            worst = max(worst, min((far(p, those[i]) for i in near(p)), default=1e9))
    return worst


def differences(a, b, ticks=1):
    """Millimetres for places, a share of one for sides and texture places. `ticks` is the step of the clips."""
    assert a.corners.keys() == b.corners.keys(), a.corners.keys() ^ b.corners.keys()
    assert a.triangles == b.triangles, "another number of triangles"
    found = {"place": 0, "side": 0, "texture": 0}
    for name in a.corners:
        for these, those in ((a.corners[name], b.corners[name]), (b.corners[name], a.corners[name])):
            near, seen = Near([c[0] for c in those]), {}
            for c in these:
                key = tuple(round(x, 6) for x in (*c[0], *c[1], *c[2]))
                if key in seen:
                    continue
                # Many corners share a place. Take the one with the most alike side and texture place.
                seen[key] = min(((far(c[1], those[i][1]) + far(c[2], those[i][2]) + 1000 * far(c[0], those[i][0]), i) for i in near(c[0])), default=(0, None))[1]
                assert seen[key] is not None, f"a corner of {name} has no partner"
                other = those[seen[key]]
                for k, what in enumerate(found):
                    found[what] = max(found[what], far(c[k], other[k]))
    found["place"] *= 1000
    assert sorted(a.joints) == sorted(b.joints) and a.clips.keys() == b.clips.keys(), (a.joints, b.joints, a.clips.keys(), b.clips.keys())
    if a.clips:
        found["joint"] = found["skin"] = 0
        for name in a.clips:
            (p, x), (q, y) = a.clips[name], b.clips[name]
            assert len(p) == len(q) and x.keys() == y.keys(), (name, len(p), len(q), x.keys(), y.keys())
            found["joint"] = max([found["joint"], *(1000 * far(p[t][j], q[t][j]) for t in range(0, len(p), ticks) for j in p[t])])
            found["skin"] = max([found["skin"], *(1000 * gap(x[t], y[t]) for t in x if t % ticks == 0)])
    return found
