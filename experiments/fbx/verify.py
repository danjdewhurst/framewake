"""Bring two models through FBX in both ways, and measure what comes back. Runs offline.

python3 -IB experiments/fbx/verify.py [NEW_DIRECTORY]

Needs Blood 0.0.25 and Blender 5.0. With Assimp on the PATH it also tries the files of a second
writer. Give a directory to keep the files.
"""

import copy
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODELS = {"glasshouse": ROOT / "scenery3d/glasshouse.glb", "lamplighter": ROOT / "rig3d/lamplighter.glb"}
KINDS = ("y-up-objects", "y-up-metres", "z-up-metres", "z-up-side", "y-up-points", "names", "late")
# See differences() in compare.py for what these are.
LIMITS = {"place": .01, "side": .001, "texture": .00001, "hold": .0001, "shape": .01, "joint": .01, "skin": .01, "face": .00001}
# The materials that an FBX file changes. Blender writes no number for what a picture decides, and
# FBX has no place for a picture of roughness and metal. The facts bring that back.
LOST = {"glasshouse": {("Enamel", what) for what in ("colour", "metal", "rough", "metallicRoughnessTexture")}, "lamplighter": set()}


# Assimp writes no roughness, no metal, and no glow without a picture.
DULL = {(name, "rough") for name in ("Structure", "Glow", "Terracotta", "Brass", "Rosette")} | {("Structure", "metal"), ("Brass", "metal")}
PLAIN = {(name, "rough") for name in ("Coat", "Skin", "Trousers", "Boots", "Ink", "Lamp", "Scarf")} | {("Lamp", "glow")}
ASSIMP = (
    {"glasshouse": DULL, "lamplighter": PLAIN},
    {"glasshouse": DULL | {("Glow", "glow")} | {("Enamel", what) for what in ("metal", "rough", "metallicRoughnessTexture")}, "lamplighter": PLAIN})


def run(*words, cwd=ROOT, refused=None):
    got = subprocess.run([str(w) for w in words], cwd=cwd, env=dict(os.environ, BLOOD_OFFLINE="1"), capture_output=True, text=True, timeout=900)
    text = got.stdout + got.stderr
    if refused is None:
        assert got.returncode == 0, (words, text[-3000:])
    else:
        assert got.returncode != 0 and refused in text, (words, got.returncode, text[-3000:])
    return got.stdout


def blender(script, *words, refused=None, first="pass"):
    return run("blender", "--background", "--factory-startup", "--python-exit-code", "1", "--python-expr", first, "--python", HERE / script, "--", *words, refused=refused)


def document(path):
    data = path.read_bytes()
    return json.loads(data[20:20 + struct.unpack_from("<I", data, 12)[0]])


def faceless(path, out):
    """The same model without face shapes."""
    data, doc = path.read_bytes(), document(path)
    rest = data[20 + struct.unpack_from("<I", data, 12)[0]:]
    for mesh in doc["meshes"]:
        mesh.pop("weights", None)
        mesh.get("extras", {}).pop("targetNames", None)
        for part in mesh["primitives"]:
            part.pop("targets", None)
    for clip in doc["animations"]:
        clip["channels"] = [c for c in clip["channels"] if c["target"]["path"] != "weights"]
    words = json.dumps(doc).encode()
    words += b" " * (-len(words) % 4)
    out.write_bytes(struct.pack("<4sIIII", b"glTF", 2, 20 + len(words) + len(rest), len(words), 0x4E4F534A) + words + rest)


def numbers(path):
    """The number of each thing by its name, which a game keeps."""
    doc = document(path)
    return {kind: {n["name"]: n["extras"]["fw_id"] for n in doc.get(kind, []) if "fw_id" in n.get("extras", {})} for kind in ("nodes", "meshes", "materials")}


def near(name, want, got, ticks=1):
    found = compare.differences(want, got, ticks)
    print(f"  {name:<42}" + "  ".join(f"{k} {v:.5f}" for k, v in found.items()), flush=True)
    assert all(v <= LIMITS[k] for k, v in found.items()), (name, found)


def notices(model):
    """The comparison has to find each of these mistakes, or a good result means nothing."""
    thing = next(iter(model.corners))

    def wrong(name, change, kind=None):
        bad = copy.deepcopy(model)
        change(bad)
        try:
            found = compare.differences(model, bad)
            assert kind and found[kind] > LIMITS[kind] or kind is None and compare.paint_changes(model, bad), f"{name} was not found: {found}"
        except AssertionError as error:
            assert "was not found" not in str(error), error

    def swap(table, a, b):
        table[a], table[b] = table[b], table[a]

    def repaint(m):
        for corners in m.corners.values():
            for c in corners:
                c.paint = {first: second, second: first}.get(c.paint, c.paint)

    def turned(m):
        for c in m.corners[thing]:
            c.place = (c.place[0], c.place[2], -c.place[1])

    def doubled(m):
        # The number of triangles stays, and each corner that is left has one like it.
        corners = m.corners[thing]
        corners[-3:] = corners[:3]

    def over(m):
        corners = m.corners[thing]
        corners[1], corners[2] = corners[2], corners[1]
    first, second = sorted({c.paint for corners in model.corners.values() for c in corners})[:2]
    wrong("two materials that changed places", repaint)
    wrong("two materials with the numbers of each other", lambda m: swap(m.materials, first, second))
    wrong("another axis", turned)
    wrong("one triangle two times and another one not at all", doubled)
    wrong("one triangle with the other side out", over, "place")
    if not model.clips:
        maps = lambda m: m.materials["Enamel"]["maps"]
        wrong("two pictures that changed places", lambda m: swap(maps(m), "baseColorTexture", "normalTexture"))
        wrong("glow that is gone", lambda m: m.materials["Glow"].update(glow=[0, 0, 0]))
        return
    walk, joint = model.clips["walk"], sorted(model.parents)[3]
    middle = sorted(walk.poses)[1]

    def heavier(m):
        c = next(c for c in m.corners[thing] if len(c.holds) == 2)
        one, two = c.holds
        c.holds = {one: c.holds[one] + .01, two: c.holds[two] - .01}
    wrong("a weight of a joint", heavier, "hold")
    wrong("another parent of a joint", lambda m: m.parents.update({joint: None}))
    wrong("one joint in one tick", lambda m: m.clips["walk"].joints[7][joint].__setitem__(1, 9), "joint")
    wrong("the skin in the middle of a clip", lambda m: m.clips["walk"].poses[middle].__setitem__(thing, [[x + .001 for x in p] for p in walk.poses[middle][thing]]), "skin")
    wrong("a face that does not move", lambda m: [m.clips["greet"].faces.__setitem__(k, [0] * len(v)) for k, v in m.clips["greet"].faces.items()], "face")
    wrong("a face shape that is flat", lambda m: [c.shapes.update(blink=(0, 0, 0)) for c in m.corners[thing]], "shape")


def main(out):
    tools, files, made = out / "tools", out / "fbx", out / "glb"
    tools.mkdir(parents=True)
    made.mkdir()
    for package, where, name in (("fbx.main", HERE, "fbx"), ("rig.main", ROOT, "rig"), ("scenery.main", ROOT, "scenery")):
        run("blood", "build", package, "--release", "-o", tools / name, cwd=where)
    blender("fixtures.py", files)
    original = {name: compare.glb(path) for name, path in MODELS.items()}
    importer = {"glasshouse": tools / "scenery", "lamplighter": tools / "rig"}

    def facts(folder, name, **more):
        """A folder of an artist: the facts, and the picture that no FBX file can say where to put."""
        folder.mkdir(exist_ok=True)
        told = json.loads((HERE / f"{name}.json").read_text())
        (folder / f"{name}.json").write_text(json.dumps(dict(told, **more)))
        if name == "glasshouse":
            doc, data = document(MODELS[name]), MODELS[name].read_bytes()
            view = doc["bufferViews"][next(i for i in doc["images"] if i["name"] == "Glaze")["bufferView"]]
            start = 28 + struct.unpack_from("<I", data, 12)[0] + view.get("byteOffset", 0)
            (folder / "glaze.png").write_bytes(data[start:start + view["byteLength"]])
        return folder / f"{name}.json"

    def both(name, source, glb, told, scale=1, ticks=1, lost=({}, LOST)):
        blender("convert.py", source, told, glb)
        converted, direct = compare.glb(glb), compare.dump(run(tools / "fbx", "dump", source), scale)
        near(f"{source.stem}, converted", original[name], converted, ticks)
        near(f"{source.stem}, read directly", original[name], direct, ticks)
        # These materials are others than in the original, and no more.
        for got, known in ((converted, lost[0].get(name, set())), (direct, lost[1][name])):
            assert compare.paint_changes(original[name], got) == known, (source.name, compare.paint_changes(original[name], got), known)
        # The importers of the games take the result as it is.
        run(importer[name], "check", glb)

    for name in MODELS:
        notices(original[name])
    print("The comparison finds each of the mistakes that were put in.")

    print("Farthest apart, in millimetres for places, face shapes, joints and skin:")
    for name in MODELS:
        for kind in KINDS:
            source = files / f"{name}-{kind}.fbx"
            if source.exists():
                # Each kind has its own folder, so that no numbers come from an earlier one.
                both(name, source, made / f"{source.stem}.glb", facts(out / f"facts-{kind}", name), ticks=2 if kind == "late" else 1)
        was, now = numbers(MODELS[name]), numbers(made / f"{name}-y-up-objects.glb")
        assert was == now or name == "lamplighter" and was["materials"] == now["materials"], (was, now)

    # Two of these files say centimetres. In one the objects are larger, and in the other the points are.
    for kind, size in (("y-up-objects", .22), ("y-up-points", .0022)):
        told = json.loads(run(tools / "fbx", "dump", files / f"glasshouse-{kind}.fbx"))
        piece = next(t for t in told["things"] if t["name"] == "Piece 1002")
        assert told["metres"] == .01 and abs(sum(x * x for x in piece["world"][:12:4]) ** .5 - size) < .00001, (kind, piece)

    # The same source again is the same file. A later version keeps the number of each thing.
    told = facts(out / "facts-again", "glasshouse")
    first, again, later = made / "first.glb", made / "again.glb", made / "later.glb"
    blender("convert.py", files / "glasshouse-names.fbx", told, first)
    book = told.with_suffix(".ids.json").read_bytes()
    blender("convert.py", files / "glasshouse-names.fbx", told, again)
    assert first.read_bytes() == again.read_bytes() and told.with_suffix(".ids.json").read_bytes() == book
    pack = out / "glasshouse.fws"
    run(tools / "scenery", "build", first, pack)
    blender("convert.py", files / "glasshouse-changed.fbx", told, later)
    old, new = numbers(first), numbers(later)
    assert all(old[kind][name] == n for kind in new for name, n in new[kind].items() if name != "Annex")
    assert new["nodes"]["Annex"] == max(old["nodes"].values()) + 1 and "Piece 1" not in new["nodes"] and old["meshes"] == new["meshes"]
    run(tools / "scenery", "build", later, pack)
    # The number of a thing that is gone is not given to another one.
    assert json.loads(told.with_suffix(".ids.json").read_text())["objects"]["names"]["Piece 1"] == old["nodes"]["Piece 1"]
    print("A later version kept the number of each thing that is still there.")

    # A source that is no good changes nothing.
    keep = lambda: (later.read_bytes(), told.with_suffix(".ids.json").read_bytes(), pack.read_bytes())
    before = keep()
    half = files / "half.fbx"
    half.write_bytes((files / "glasshouse-names.fbx").read_bytes()[:-90000])
    for source, reason in ((half, "convert: "), (files / "lamplighter-names.fbx", "The facts name the material Enamel")):
        blender("convert.py", source, told, later, refused=reason)
        assert keep() == before
    run(tools / "fbx", "check", half, refused="fbx: ")
    told.write_text(told.read_text().replace('"licence"', '"license"'))
    blender("convert.py", files / "glasshouse-names.fbx", told, later, refused="The facts need project, id, source, licence and credit")
    assert keep() == before
    print("A damaged source, another model and facts without a licence changed no file.")

    # A number belongs to one thing for good, if it is from the source or from the numbers file.
    plain = out / "facts-ids.json"
    plain.write_text(json.dumps(dict(project=720, id=9300, source="Boxes", licence="MIT", credit="Framewake contributors")))
    book, glb = plain.with_suffix(".ids.json"), made / "ids.glb"

    def step(name, refused=None, out=None, **more):
        before = [p.read_bytes() if p.exists() else None for p in (book, glb)], sorted(made.iterdir()), sorted(plain.parent.iterdir())
        blender("convert.py", files / f"ids-{name}.fbx", plain, out or glb, refused=refused, **more)
        # What fails leaves all files as they were, and no others beside them.
        assert not refused or before == ([p.read_bytes() if p.exists() else None for p in (book, glb)], sorted(made.iterdir()), sorted(plain.parent.iterdir())), name
    # The disk can also fail at the last moment, when the numbers are written and the GLB is not.
    # From then on nothing can be written, so the way back may not need that.
    full = """import builtins, io, os; real, look = os.replace, os.open
def no(*_, **__): raise OSError("No space for more")
def replace(a, b):
    if str(b).endswith(".glb"):
        io.open = builtins.open = no
        os.open = lambda path, flags, *a, **k: no() if flags & (os.O_WRONLY | os.O_RDWR) else look(path, flags, *a, **k)
        raise OSError("No space")
    real(a, b)
os.replace = replace"""
    late = "ids.glb cannot be written, so the numbers are as they were. No space"
    step("given", late, first=full)
    (made / "folder.glb").mkdir()
    step("given", "the output a .glb file in a folder that is there", out=made / "folder.glb")
    (made / "folder.glb").rmdir()
    step("given")
    assert numbers(made / "ids.glb")["nodes"] == {"One": 1, "Other": 2}
    step("taken", "Late of the objects has the fw_id 2, and facts-ids.ids.json has that for Other")
    step("changed", "Other of the objects has the fw_id 9, and facts-ids.ids.json has 2 for it")
    # Another editor can end its lines in another way. The way back keeps each byte.
    book.write_bytes(book.read_bytes().replace(b"\n", b"\r\n"))
    step("gone", late, first=full)
    step("gone")
    assert numbers(made / "ids.glb")["nodes"] == {"Other": 2, "Two": 3}
    step("renamed")
    step("silent")
    assert numbers(made / "ids.glb")["nodes"] == {"Uno": 1, "Other": 2}
    whole = book.read_bytes()
    for bad in (b"", b"{}", b"["):
        book.write_bytes(bad)
        step("silent", "convert: ")
    book.write_bytes(whole)
    print("No number went to another thing, and a disk that is full changed no file.")

    # Blender gives one of two meshes with the same name an end. It can be either of them.
    plain = out / "facts-cube.json"
    plain.write_text(json.dumps(dict(project=720, id=9300, source="Boxes", licence="MIT", credit="Framewake contributors")))
    book, glb = plain.with_suffix(".ids.json"), made / "cube.glb"

    def cubes(name, **want):
        step(name)
        doc = document(glb)
        got = {n["name"]: doc["meshes"][n["mesh"]]["extras"]["fw_id"] for n in doc["nodes"]}
        assert got == want, (name, got)
    cubes("cube", Left=1)
    cubes("cube-two", Left=1, Right=2)
    cubes("cube-turned", Left=1, Right=2)
    step("cube-taken", "Sphere of the meshes has the fw_id 2, and facts-cube.ids.json has that for a mesh of Right")
    cubes("cube-more", Another=1, Left=1, Right=2)
    cubes("cube-less", Another=1, Right=2)
    cubes("cube-right", Right=2)
    cubes("cube-late", Late=3, Left=1)
    step("cube-joined", "Left and Right have one mesh now, and had others before")
    step("cube-given", "has the fw_id 2, and facts-cube.ids.json says something else")
    step("cube-merged", "Left and Right have one mesh now, and had others before")
    cubes("cube-two-ids", Left=1, Right=2)
    step("cube-merged", "Left and Right have one mesh now, and had others before")
    print("Meshes with one name kept their numbers when others came and went.")

    # An FBX file often has JPEG in it, or a PNG with a list of colours or with lines out of order.
    for kind in ("jpeg", "listed", "woven"):
        blender("convert.py", files / f"{kind}.fbx", plain, made / f"{kind}.glb")
        assert [i["mimeType"] for i in document(made / f"{kind}.glb")["images"]] == ["image/png"]
        run(tools / "scenery", "check", made / f"{kind}.glb")
    blender("convert.py", files / "lamplighter-picture.fbx", facts(out / "facts-picture", "lamplighter"), made / "picture.glb", refused="the rig importer takes plain colours only")

    # What the importers do not take is refused, or named if it is left out.
    plain = out / "facts-plain.json"
    plain.write_text(json.dumps(dict(project=720, id=9300, source="Pane", licence="MIT", credit="Framewake contributors")))
    blender("convert.py", files / "pane.fbx", plain, made / "pane.glb", refused="Glass lets light through")
    blender("convert.py", files / "swing.fbx", plain, made / "swing.glb", refused="moves things without a skeleton")
    assert not (made / "pane.glb").exists() and not (made / "swing.glb").exists()
    plain.write_text(json.dumps(dict(json.loads(plain.read_text()), materials={"Glass": {"opaque": True}})))
    said = blender("convert.py", files / "pane.fbx", plain, made / "pane.glb")
    assert "camera Camera" in said and "light Point" in said, said
    run(tools / "scenery", "check", made / "pane.glb")
    left = json.loads(run(tools / "fbx", "check", files / "pane.fbx"))["left_out"]
    assert sorted(left) == ["Camera objects", "Light objects"], left
    assert "motion of things that are not joints" in json.loads(run(tools / "fbx", "check", files / "swing.fbx"))["left_out"]
    print("Glass, motion without a skeleton, a camera and a lamp were refused or named.")

    if shutil.which("assimp"):
        # This writer says centimetres and writes metres, so each way needs the scale.
        face = files / "lamplighter-face.fbx"
        run("assimp", "export", MODELS["lamplighter"], face)
        blender("convert.py", face, facts(out / "facts-face", "lamplighter", scale=100), made / "face.glb", refused="two face shapes with the name blink")
        plain = files / "faceless.glb"
        faceless(MODELS["lamplighter"], plain)
        original["lamplighter"] = compare.glb(plain)
        for name, model in (("glasshouse", MODELS["glasshouse"]), ("lamplighter", plain)):
            source = files / f"{name}-assimp.fbx"
            run("assimp", "export", model, source)
            both(name, source, made / f"{source.stem}.glb", facts(out / "facts-assimp", name, scale=100), scale=100, lost=ASSIMP)
        text = files / "lamplighter-text.fbx"
        run("assimp", "export", plain, text, "-ffbxa")
        blender("convert.py", text, facts(out / "facts-text", "lamplighter", scale=100), made / "text.glb")
        near("lamplighter-text, converted", original["lamplighter"], compare.glb(made / "text.glb"))
        run(tools / "fbx", "check", text, refused="no binary FBX file")
    else:
        print("Assimp is not here, so only the files of Blender were tried.")
    print("Both ways give the same models.")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        main(Path(sys.argv[1]).resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="framewake-fbx-") as d:
            main(Path(d))
