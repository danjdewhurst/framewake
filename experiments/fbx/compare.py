"""Measure how far two readings of one model are apart. Each side is a GLB, or the JSON of `fbx dump`.

Used by verify.py. It reads the GLB by itself, without an importer of Framewake or Blender.
"""

from bisect import bisect_right
from hashlib import sha256
import json
from math import sqrt
import struct

KINDS = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


# What FBX calls the pictures of a material.
ROLES = {"DiffuseColor": "baseColorTexture", "NormalMap": "normalTexture", "EmissiveColor": "emissiveTexture"}


class Corner:
    """A corner of a triangle, in the bind pose: where it is, its material, and what moves it."""
    __slots__ = ("place", "side", "texture", "paint", "holds", "shapes")

    def __init__(self, place, side, texture, paint, holds=None, shapes=None):
        self.place, self.side, self.texture, self.paint, self.holds, self.shapes = place, side, texture, paint, holds or {}, shapes or {}


class Clip:
    """`joints` has the place of each joint for each tick. `poses` has the corners of each object for
    each tenth tick and the last one, without the face. `faces` has how much of each face shape there is."""

    def __init__(self, joints, poses, faces):
        self.joints, self.poses, self.faces = joints, poses, faces


class Model:
    """World places in metres, with Y up. Three corners after each other are a triangle. `shapes` has the names of the face shapes of each object."""

    def __init__(self):
        self.corners, self.materials, self.clips, self.parents, self.shapes, self.faces = {}, {}, {}, {}, {}, False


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

    def picture(t):
        view = doc["bufferViews"][doc["images"][doc["textures"][t["index"]]["source"]]["bufferView"]]
        at = start + view.get("byteOffset", 0)
        return view["byteLength"], sha256(data[at:at + view["byteLength"]]).hexdigest()

    model, still = Model(), worlds({})
    model.faces = True
    for m in doc["materials"]:
        p = m.get("pbrMetallicRoughness", {})
        strong = m.get("extensions", {}).get("KHR_materials_emissive_strength", {}).get("emissiveStrength", 1)
        model.materials[m["name"]] = {
            "colour": p.get("baseColorFactor", [1, 1, 1])[:3], "metal": p.get("metallicFactor", 1), "rough": p.get("roughnessFactor", 1),
            "glow": [strong * x for x in m.get("emissiveFactor", [0, 0, 0])],
            "maps": {k: picture(v) for k, v in [*m.items(), *p.items()] if k.endswith("Texture")}}
    joints = doc["skins"][0]["joints"] if doc.get("skins") else []
    names = {j: nodes[j]["name"] for j in joints}
    skinned = {}
    for i, n in enumerate(nodes):
        if "mesh" not in n:
            continue
        skin, mesh, world = "skin" in n, doc["meshes"][n["mesh"]], still[i]
        model.shapes[n["name"]] = shapes = mesh.get("extras", {}).get("targetNames", [])
        # A side turns with the inverse of the matrix. Here the cofactors do the same.
        sides, m = [[0] * 3 for _ in range(3)], world
        for r in range(3):
            for c in range(3):
                a, b, p, q = (r + 1) % 3, (r + 2) % 3, (c + 1) % 3, (c + 2) % 3
                sides[r][c] = m[4 * a + p] * m[4 * b + q] - m[4 * a + q] * m[4 * b + p]
        out, blends = [], []
        for part in mesh["primitives"]:
            at = part["attributes"]
            places, normals = rows(at["POSITION"]), rows(at["NORMAL"])
            maps = rows(at["TEXCOORD_0"]) if "TEXCOORD_0" in at else [(0, 1)] * len(places)
            moves = [rows(t["POSITION"]) for t in part.get("targets", [])]
            holds = [{names[joints[j]]: w for j, w in zip(js, ws) if w} for js, ws in zip(rows(at["JOINTS_0"]), rows(at["WEIGHTS_0"]))] if skin else [{}] * len(places)
            for k in [r[0] for r in rows(part["indices"])]:
                side = normals[k] if skin else unit([sum(sides[r][c] * normals[k][c] for c in range(3)) for r in range(3)])
                out.append(Corner(places[k] if skin else point(world, places[k]), side, (maps[k][0], 1 - maps[k][1]),
                                  doc["materials"][part["material"]]["name"], holds[k], {name: move[k] for name, move in zip(shapes, moves)}))
        model.corners[n["name"]] = out
        if skin:
            skinned[n["name"]] = (i, out)
    if not joints:
        return model
    for j in joints:
        up = above.get(j)
        model.parents[names[j]] = names.get(up)
    binds = {names[j]: [m[4 * c + r] for r in range(4) for c in range(4)] for j, m in zip(joints, rows(doc["skins"][0]["inverseBindMatrices"]))}
    for clip in doc["animations"]:
        tracks = []
        for c in clip["channels"]:
            s = clip["samplers"][c["sampler"]]
            at, values, width = [r[0] for r in rows(s["input"])], rows(s["output"]), len(rows(s["output"])) // doc["accessors"][s["input"]]["count"]
            if c["target"]["path"] == "weights":
                values = [[v[0] for v in values[k:k + width]] for k in range(0, len(values), width)]
            assert len(values) == len(at), (clip["name"], c["target"])
            tracks.append((c["target"]["node"], c["target"]["path"], at, values, s.get("interpolation")))
        last = round(60 * max(t[2][-1] for t in tracks))
        places, poses, faces = [], {}, {}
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
            places.append({names[j]: [world[j][3], world[j][7], world[j][11]] for j in joints})
            for name, (node, _) in skinned.items():
                for shape, much in zip(model.shapes[name], moved.get(node, {}).get("weights", [0] * len(model.shapes[name]))):
                    faces.setdefault((name, shape), []).append(much)
            if tick % 10 == 0 or tick == last:
                mixed = {names[j]: times(world[j], binds[names[j]]) for j in joints}
                poses[tick] = {name: posed(out, mixed) for name, (_, out) in skinned.items()}
        model.clips[clip["name"]] = Clip(places, poses, faces)
    return model


def posed(corners, mixed):
    done, out = {}, []
    for c in corners:
        key = (c.place, tuple(c.holds.items()))
        if key not in done:
            parts = [(w, point(mixed[j], c.place)) for j, w in c.holds.items()]
            done[key] = [sum(w * v[k] for w, v in parts) for k in range(3)]
        out.append(done[key])
    return out


def dump(text, scale=1):
    doc, model = json.loads(text), Model()
    for m in doc["materials"]:
        if m["name"]:
            model.materials[m["name"]] = {"colour": m["colour"], "metal": m["metal"], "rough": m["rough"], "glow": m["glow"],
                                          "maps": {ROLES[t["use_for"]]: (t["embedded"], None) for t in m["textures"]}}
    things, points = doc["things"], {}
    for m in doc["meshes"]:
        flat, name, holds = m["corners"], things[m["thing"]]["name"], [{} for _ in range(m["points"])]
        assert name not in model.corners, f"two objects have the name {name}"
        for h in m["holds"]:
            for p, w in zip(h["points"], h["weights"]):
                if w:
                    holds[p][h["joint"]] = holds[p].get(h["joint"], 0) + w
        model.corners[name] = [Corner(tuple(scale * x for x in flat[k:k + 3]), flat[k + 3:k + 6], flat[k + 6:k + 8], m["materials"][paint], holds[p])
                               for k, p, paint in zip(range(0, len(flat), 8), m["point"], m["paint"])]
        model.shapes[name], points[m["thing"]] = m["shapes"], (name, m["point"])
    wide = 3 * len(doc["joints"])
    for t in things:
        if t["kind"] == "LimbNode":
            up = things[t["parent"]] if t["parent"] >= 0 else {"kind": ""}
            model.parents[t["name"]] = up["name"] if up["kind"] == "LimbNode" else None
    for c in doc["clips"]:
        flat, poses = [scale * x for x in c["joints"]], {}
        for p in c["poses"]:
            (name, order), at = points[p["thing"]], [scale * x for x in p["points"]]
            poses.setdefault(p["tick"], {})[name] = [at[3 * k:3 * k + 3] for k in order]
        places = [{name: flat[t * wide + 3 * k:t * wide + 3 * k + 3] for k, name in enumerate(doc["joints"])} for t in range(c["ticks"] + 1)]
        model.clips[c["name"].split("|")[-1]] = Clip(places, poses, {})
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


def same(what, a, b):
    assert a == b, f"{what}: {a} and {b}"


def apart(a, b):
    """The largest difference of two sets of numbers with names. What one does not have is zero."""
    return max((abs(a.get(k, 0) - b.get(k, 0)) for k in a.keys() | b.keys()), default=0)


def gap(c, o, faces):
    """How far two corners are apart in each way."""
    gaps = {"place": 1000 * far(c.place, o.place), "side": far(c.side, o.side), "texture": far(c.texture, o.texture)}
    if c.holds or o.holds:
        gaps["hold"] = apart(c.holds, o.holds)
    if faces and c.shapes:
        gaps["shape"] = max(1000 * far(c.shapes[n], o.shapes[n]) for n in c.shapes)
    return gaps


def differences(a, b, ticks=1):
    """Millimetres for places, joints, skin and face shapes. A share of one for sides, texture
    places, holds and the strength of a shape. `ticks` is the step of the clips.

    Each triangle has to have a partner of its own with the same material and the same way around.
    Then the corners of that partner have to go the same way in each pose. What only one side can say, such as the corners of a face shape, is
    not in the result.
    """
    same("objects", sorted(a.corners), sorted(b.corners))
    found, pairs = {"place": 0, "side": 0, "texture": 0}, {}

    def more(what, much):
        found[what] = max(found.get(what, 0), much)
    faces = a.faces and b.faces
    for name in a.corners:
        mine, yours = a.corners[name], b.corners[name]
        same(f"corners of {name}", len(mine), len(yours))
        same(f"face shapes of {name}", sorted(a.shapes[name]), sorted(b.shapes[name]))
        pairs[name], middle = [], lambda t: [sum(c.place[k] for c in t) / 3 for k in range(3)]
        these, those = ([c[k:k + 3] for k in range(0, len(c), 3)] for c in (mine, yours))
        near, taken = Near([middle(t) for t in those]), set()
        for i, t in enumerate(these):
            best = None
            for k in near(middle(t)):
                for turn in range(3) if k not in taken else ():
                    score = None
                    for c, o in zip(t, those[k][turn:] + those[k][:turn]):
                        gaps = gap(c, o, faces) if c.paint == o.paint else None
                        if gaps is None:
                            break
                        score = gaps if score is None else {what: max(much, score[what]) for what, much in gaps.items()}
                    else:
                        if best is None or sum(score.values()) < sum(best[2].values()):
                            best = k, turn, score
            assert best, f"a triangle of {name} at {middle(t)} with {t[0].paint} has no partner"
            taken.add(best[0])
            for what, much in best[2].items():
                more(what, much)
            pairs[name] += [(3 * i + n, 3 * best[0] + (n + best[1]) % 3) for n in range(3)]
    same("joints", a.parents, b.parents)
    same("clips", sorted(a.clips), sorted(b.clips))
    for name, one in a.clips.items():
        two = b.clips[name]
        same(f"ticks of {name}", len(one.joints), len(two.joints))
        same(f"poses of {name}", sorted(one.poses), sorted(two.poses))
        for t in range(0, len(one.joints), ticks):
            for j in a.parents:
                more("joint", 1000 * far(one.joints[t][j], two.joints[t][j]))
        for t in one.poses:
            if t % ticks == 0:
                same(f"skins of {name}", sorted(one.poses[t]), sorted(two.poses[t]))
                for thing, mine in one.poses[t].items():
                    for i, k in pairs[thing]:
                        more("skin", 1000 * far(mine[i], two.poses[t][thing][k]))
        if faces:
            same(f"moving faces of {name}", sorted(one.faces), sorted(two.faces))
            for key, much in one.faces.items():
                for t in range(0, len(much), ticks):
                    more("face", abs(much[t] - two.faces[key][t]))
    return found


def paint_changes(want, got):
    """What is another one in the materials: a set of (material, what)."""
    same("materials", sorted(want.materials), sorted(got.materials))
    out = set()
    for name, a in want.materials.items():
        b = got.materials[name]
        for what in ("colour", "metal", "rough", "glow"):
            x, y = a[what], b[what]
            if max(abs(p - q) for p, q in zip(x, y)) > .001 if isinstance(x, list) else abs(x - y) > .001:
                out.add((name, what))
        for role in a["maps"].keys() | b["maps"].keys():
            (size, digest), (other, second) = a["maps"].get(role, (0, None)), b["maps"].get(role, (0, None))
            if size != other or digest and second and digest != second:
                out.add((name, role))
    return out
