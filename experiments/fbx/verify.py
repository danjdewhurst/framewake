"""Bring two models through FBX in both ways, and measure what comes back. Runs offline.

python3 -IB experiments/fbx/verify.py [NEW_DIRECTORY]

Needs Blood 0.0.25 and Blender 5.0. With Assimp on the PATH it also tries the files of a second
writer. Give a directory to keep the files.
"""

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
KINDS = ("y-up-objects", "y-up-points", "z-up-metres", "z-up-points", "names", "late")
# Millimetres for places, joints and skin. A share of one for sides and texture places.
LIMITS = {"place": .01, "side": .001, "texture": .00001, "joint": .01, "skin": .01}


def run(*words, cwd=ROOT, refused=None):
    got = subprocess.run([str(w) for w in words], cwd=cwd, env=dict(os.environ, BLOOD_OFFLINE="1"), capture_output=True, text=True, timeout=900)
    text = got.stdout + got.stderr
    if refused is None:
        assert got.returncode == 0, (words, text[-3000:])
    else:
        assert got.returncode != 0 and refused in text, (words, got.returncode, text[-3000:])
    return got.stdout


def blender(script, *words, refused=None):
    return run("blender", "--background", "--factory-startup", "--python-exit-code", "1", "--python", HERE / script, "--", *words, refused=refused)


def document(path):
    data = path.read_bytes()
    return json.loads(data[20:20 + struct.unpack_from("<I", data, 12)[0]])


def numbers(path):
    """The number of each thing by its name, which a game keeps."""
    doc = document(path)
    return {kind: {n["name"]: n["extras"]["fw_id"] for n in doc.get(kind, []) if "fw_id" in n.get("extras", {})} for kind in ("nodes", "meshes", "materials")}


def near(name, want, got, ticks=1):
    found = compare.differences(want, got, ticks)
    print(f"  {name:<42}" + "  ".join(f"{k} {v:.5f}" for k, v in found.items()), flush=True)
    assert all(v <= LIMITS[k] for k, v in found.items()), (name, found)


def same_paint(want, got, without=()):
    """Colour, metal, roughness and the use of each picture. FBX has no place for a roughness picture."""
    assert want.keys() == got.keys()
    for name in want.keys() - set(without):
        a, b = want[name], got[name]
        assert all(abs(x - y) < .001 for x, y in zip([*a["colour"], a["metal"], a["rough"]], [*b["colour"], b["metal"], b["rough"]])), (name, a, b)
        assert len(a["maps"]) == len(b["maps"]), (name, a, b)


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

    def both(name, source, glb, told, scale=1, ticks=1, paint=True):
        blender("convert.py", source, told, glb)
        converted, direct = compare.glb(glb), compare.dump(run(tools / "fbx", "dump", source), scale)
        near(f"{source.stem}, converted", original[name], converted, ticks)
        near(f"{source.stem}, read directly", original[name], direct, ticks)
        if paint:
            same_paint(original[name].materials, converted.materials)
            same_paint(original[name].materials, direct.materials, without=("Enamel",))
        # The importers of the games take the result as it is.
        run(importer[name], "check", glb)

    print("Farthest apart, in millimetres for places, joints and skin:")
    for name in MODELS:
        for kind in KINDS:
            source = files / f"{name}-{kind}.fbx"
            if source.exists():
                # Each kind has its own folder, so that no numbers come from an earlier one.
                both(name, source, made / f"{source.stem}.glb", facts(out / f"facts-{kind}", name), ticks=2 if kind == "late" else 1)
        was, now = numbers(MODELS[name]), numbers(made / f"{name}-y-up-objects.glb")
        assert was == now or name == "lamplighter" and was["materials"] == now["materials"], (was, now)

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
    assert json.loads(told.with_suffix(".ids.json").read_text())["objects"]["Piece 1"] == old["nodes"]["Piece 1"]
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
    print("Glass, motion without a skeleton, a camera and a lamp were refused or named.")

    if shutil.which("assimp"):
        # This writer says centimetres and writes metres, so each way needs the scale.
        for name in MODELS:
            source = files / f"{name}-assimp.fbx"
            run("assimp", "export", MODELS[name], source)
            both(name, source, made / f"{source.stem}.glb", facts(out / "facts-assimp", name, scale=100), scale=100, paint=False)
        text = files / "lamplighter-text.fbx"
        run("assimp", "export", MODELS["lamplighter"], text, "-ffbxa")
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
