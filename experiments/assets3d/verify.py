"""Checks against the real Blender export, with deterministic mutations."""
from copy import deepcopy
from math import cos, nextafter, radians, sin
from pathlib import Path
import struct
import sys
import tempfile
from unittest.mock import patch
import zlib

from convert import LIMIT, build, chunks, collision_axis, compose, convert, local, texture
from host import WORDS, c, load, main as host_main, pack, png, preview, render, replace


if not __debug__:
    raise SystemExit("Verification requires assertions. Disable Python optimization.")


def by_id(doc):
    # Blender 4.5 and 5.2 emit different object orders for this project.
    return {node["extras"]["fw_id"]: i for i, node in enumerate(doc["nodes"])}


def draws_by_id(scene):
    return {scene[i]: scene[i+1:i+14] for i in range(1035, 1035+14*scene[9], 14)}


def check_beacon_export(out, beacon):
    doc, binary = chunks((out/"beacon.glb").read_bytes())
    assert not {"images", "textures", "samplers"}.intersection(doc)
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            assert set(primitive["attributes"]) == {"POSITION", "NORMAL"}
    assert convert(doc, binary) == bytes(beacon)
    assert beacon[2:11] == [190, -126000, -20160, -90000, 126000, 0, 90000, 17, 11]
    draws = draws_by_id(beacon)
    assert draws[116][4::4] == [-14500,37800,-1500]
    # Both guides and all four arrow arms share the same untextured mesh.
    assert len({draws[i][0] for i in range(120, 126)}) == 1
    assert draws[122][1:] == [5000,0,1992,10000, 0,400,0,200, -8660,0,1150,3800]
    assert draws[123][1:] == [5000,0,-1992,10000, 0,400,0,200, 8660,0,1150,-3800]
    for offset in {draw[0] for draw in draws.values()}:
        assert beacon[offset+3] == 0
        for vertex in range(beacon[offset]):
            uv = offset+4+8*vertex+6
            assert beacon[uv:uv+2] == [0, 0]


def check_preview(out, pixels):
    # Both invalid directories can normalize to the real library directory.
    for name in ("missing-folder", "beacon.pack"):
        with patch.object(c, "CDLL") as loader:
            try:
                load(out/name/"..")
            except (ValueError, OSError):
                pass
            else:
                raise AssertionError("preview accepted an invalid library directory")
            loader.assert_not_called()
    with tempfile.TemporaryDirectory() as temp:
        source, target = Path(temp)/"quay.pack", Path(temp)/"quay.png"
        data = (out/"beacon.pack").read_bytes()
        source.write_bytes(data[:-4])
        try:
            preview(out, source, target)
        except ValueError:
            pass
        else:
            raise AssertionError("preview accepted a truncated pack")
        assert not target.exists()
        source.write_bytes(data)
        with patch.object(c, "CDLL") as loader:
            try:
                host_main(["preview", "", str(source), str(target)])
            except ValueError as error:
                assert "nonempty build directory" in str(error)
            else:
                raise AssertionError("preview accepted an empty directory argument")
            loader.assert_not_called()
        preview(out, source, target)
        assert target.read_bytes() == png(pixels)
        for used in (target, source):
            try:
                preview(out, source, used)
            except FileExistsError:
                continue
            raise AssertionError("preview should refuse an existing file")
        assert source.read_bytes() == data and target.read_bytes() == png(pixels)


def check_export(out, original, visual, trial):
    raw = (out/"original.glb").read_bytes()
    doc, binary = chunks(raw)
    assert convert(doc, binary) == bytes(original)
    ids = by_id(doc)
    pointer = doc["nodes"][ids[40]]["mesh"]
    assert original[2:11] == [90, -140400, -18000, -104400, 140400, 0, 104400, 7, 4]
    assert visual[:1133] == original[:1133] and bytes(visual) != bytes(original)
    assert trial[4] == -9000 and trial[7] == 9000

    # Blender (x,y,z) -> (x,z,-y). The pivot rotates both instances by 90 degrees.
    draws = draws_by_id(original)
    assert list(draws) == [10, 21, 22, 31, 32, 33, 40]
    assert draws[10][1:] == [80000,0,0,0, 0,4000,0,-2000, 0,0,60000,0]
    assert draws[21][0] == draws[22][0]
    assert draws[21][1:] == [0,0,15000,-16500, 0,15000,0,7500, -15000,0,0,-6000]
    assert draws[22][1:] == [0,0,-15000,16500, 0,15000,0,7500, -15000,0,0,-6000]
    assert draws[31][0] == draws[32][0] == draws[33][0]
    assert draws[31][4::4] == [-16500,7500,1575]
    assert draws[40][4::4] == [0,2300,14500]
    # Blender uniquifies object names. Rebuild a legal duplicate-name export with reversed arrays.
    other = deepcopy(doc)
    for node in other["nodes"]:
        node["name"] = "Parcel"
        if "children" in node:
            node["children"] = [8-i for i in reversed(node["children"])]
        if "mesh" in node:
            node["mesh"] = 4-node["mesh"]
    other["nodes"].reverse()
    other["meshes"].reverse()
    other["scenes"][0]["nodes"] = [8-i for i in reversed(other["scenes"][0]["nodes"])]
    assert convert(other, binary) == bytes(original)

    def reject(fn, *args):
        try:
            fn(*args)
        except (ValueError, KeyError, zlib.error):
            return
        raise AssertionError(f"unexpected acceptance by {fn.__name__}")

    def drop_uv(scene, mesh):
        # Remove the accessor too, so unused-accessor rejection cannot mask a missing UV.
        index = scene["meshes"][mesh]["primitives"][0]["attributes"].pop("TEXCOORD_0")
        scene["accessors"].pop(index)
        for item in scene["meshes"]:
            prim = item["primitives"][0]
            if prim["indices"] > index:
                prim["indices"] -= 1
            for key, value in prim["attributes"].items():
                if value > index:
                    prim["attributes"][key] -= 1

    def zero_uv(words, offset):
        for vertex in range(words[offset]):
            start = offset+4+8*vertex+6
            words[start:start+2] = [0, 0]

    tables = ("images", "textures", "samplers")
    for key in tables:
        partial = deepcopy(doc)
        del partial[key]
        reject(convert, partial, binary)
    missing = deepcopy(doc)
    drop_uv(missing, 0)
    reject(convert, missing, binary)
    mixed = deepcopy(doc)
    drop_uv(mixed, pointer)
    expected = type(original).from_buffer_copy(original)
    zero_uv(expected, draws[40][0])
    assert convert(mixed, binary) == bytes(expected)

    solid = deepcopy(doc)
    for key in tables:
        del solid[key]
    reject(convert, solid, binary)
    del solid["materials"][0]["pbrMetallicRoughness"]
    expected = type(original).from_buffer_copy(original)
    expected[11:1035] = [0xffffff]*1024
    deck = draws[10][0]
    expected[deck+2:deck+4] = [0xffffff, 0]
    assert convert(solid, binary) == bytes(expected)
    for key in tables:
        reject(convert, {**solid, key: doc[key]}, binary)
    for pbr in (None, {"baseColorFactor": [1, 1, 1, .5]}):
        bad = deepcopy(solid)
        bad["materials"][0]["pbrMetallicRoughness"] = pbr
        reject(convert, bad, binary)
    bad_uv = bytearray(binary)
    struct.pack_into("<f", bad_uv, doc["bufferViews"][2]["byteOffset"], 1.5)
    reject(convert, solid, bad_uv)
    for mesh in range(len(solid["meshes"])):
        drop_uv(solid, mesh)
    for offset in {draw[0] for draw in draws.values()}:
        zero_uv(expected, offset)
    assert convert(solid, binary) == bytes(expected)

    def nested(y):
        scene = deepcopy(doc)
        def rotation(degrees):
            angle = radians(degrees)/2
            return [0, 0, sin(angle), cos(angle)]
        scene["nodes"][ids[10]].update(scale=[1, y, 2], children=[9])
        scene["nodes"].extend([
            {"extras": {"fw_id": 91}, "rotation": rotation(45), "scale": [1, .01, 1], "children": [10]},
            {"extras": {"fw_id": 92}, "rotation": rotation(-44), "mesh": 0},
        ])
        return scene

    # The final rotation can flip handedness on the packing grid despite a nonzero determinant.
    for sign in (1, -1):
        reject(convert, nested(sign*.0001), binary)
        packed = convert(nested(sign*.0002), binary)
        a, b, _, _, d, e = struct.unpack_from("<6i", packed, 4*(1035+7*14+2))
        assert sign*(a*e-b*d) > 0

    # Rounding nearly proportional rows would produce a large negative packed determinant.
    uncertain = local({})
    uncertain[0][:2] = [1, .712345]
    uncertain[1][:2] = [.34567, nextafter(.712345*.34567, 0)]
    reject(compose, uncertain, local({}), -1)

    def triangle(b, c):
        data = bytearray(binary)
        index_start = doc["bufferViews"][3]["byteOffset"]
        for i, point in zip(struct.unpack_from("<3H", binary, index_start), ((0, 0, 0), b, c)):
            struct.pack_into("<3f", data, doc["bufferViews"][0]["byteOffset"]+12*i, *point)
        return data

    # Collinear before packing, collapsed only after packing, and a small valid triangle.
    reject(convert, doc, triangle((1/8192, 1/16384, 0), (1/4096, 1/8192, 0)))
    reject(convert, doc, triangle((1, 0, 0), (0, 1/32768, 0)))
    convert(doc, triangle((1/8192, 0, 0), (0, 1/8192, 0)))

    box = deepcopy(doc)
    box["nodes"][ids[90]].update(scale=[1/32]*3, translation=[0]*3)
    assert struct.unpack_from("<6i", convert(box, binary), 12) == (-563,)*3 + (563,)*3
    for sign in (1, -1):
        assert collision_axis(sign*nextafter(1/64, 0)) == sign*562
        assert collision_axis(sign*nextafter(1/64, 1)) == sign*563
        assert collision_axis(sign*50) == sign*1800000
        reject(collision_axis, sign*nextafter(50, 51))


    for data in (raw[:12], raw[:-1], raw+b"x", bytes(LIMIT+1), raw[:12]+b"\xff"*4+raw[16:],
                 raw[:16]+b"AAAA"+raw[20:], raw[:20]+b"["*20+raw[40:]):
        reject(chunks, data)
    with tempfile.TemporaryDirectory() as temp:
        source, target = Path(temp)/"bad.glb", Path(temp)/"active.pack"
        source.write_bytes(raw[:-1])
        target.write_bytes(bytes(original))
        reject(build, source, target)
        assert target.read_bytes() == bytes(original)

    for change in (
        lambda d: d.update(extensionsRequired=["KHR_draco_mesh_compression"]),
        lambda d: d.update(animations=[]),
        lambda d: d["buffers"][0].update(uri="file:///unavailable"),
        lambda d: d["images"][0].update(uri="https://invalid.example/"),
        lambda d: d["images"][0].update(mimeType="image/jpeg"),
        lambda d: d["textures"][0].update(sampler=False),
        lambda d: d["textures"][0].update(source=False),
        lambda d: d["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"].update(index=False),
        lambda d: d["materials"][0].update(alphaMode="BLEND"),
        lambda d: d["bufferViews"][0].update(byteLength=2**32),
        lambda d: d["buffers"][0].update(byteLength=0),
        lambda d: d["accessors"][0].update(count=257),
        lambda d: d["accessors"][3].update(count=35),
        lambda d: d["nodes"][ids[10]].update(mesh=-1),
        lambda d: d["nodes"][ids[10]].update(children=[ids[10]]),
        lambda d: d["nodes"][ids[20]].update(children=[ids[21], ids[21]]),
        lambda d: d["nodes"][ids[20]].update(rotation=[0]*4),
        lambda d: d["nodes"][ids[10]].update(scale=[1,0,1]),
        lambda d: d["nodes"][ids[10]].update(translation=[float("nan"),0,0]),
        lambda d: d["nodes"][ids[90]].update(mesh=pointer),
        lambda d: d["nodes"][ids[10]]["extras"].update(fw_id=90),
        lambda d: d["nodes"][ids[10]].pop("mesh"),
        lambda d: d["meshes"][0].update(primitives=[]),
        lambda d: d["meshes"][0]["primitives"][0]["attributes"].pop("NORMAL"),
        lambda d: d["scenes"][0].update(nodes=[]),
        lambda d: d["nodes"].extend([{}]*56),
    ):
        bad = deepcopy(doc)
        change(bad)
        reject(convert, bad, binary)
    for view, value in ((0, struct.pack("<f", float("inf"))), (3,b"\xff\xff"), (4,b"\0")):
        start = doc["bufferViews"][view].get("byteOffset", 0)
        reject(convert, doc, binary[:start]+value+binary[start+len(value):])
    png = (out/"grid.png").read_bytes()
    reject(texture, png[:-1])
    reject(texture, png[:-1]+b"!")
    bomb = b"IDAT"+zlib.compress(bytes(32000))
    reject(texture, png[:33]+struct.pack(">I",len(bomb)-4)+bomb+struct.pack(">I",zlib.crc32(bomb))+png[-12:])


def identity_edits(out):
    doc, binary = chunks((out/"original.glb").read_bytes())
    changed, added, removed = (deepcopy(doc) for _ in range(3))
    pointer = by_id(doc)[40]
    changed["nodes"][pointer]["extras"]["fw_id"] = 41
    added["scenes"][0]["nodes"].append(len(added["nodes"]))
    added["nodes"].append(changed["nodes"][pointer])
    roots = removed["scenes"][0]["nodes"]
    roots.remove(pointer)
    removed["nodes"].pop(pointer)
    # The pointer is an independent leaf. Repair all indices after its removal.
    for refs in [roots] + [node["children"] for node in removed["nodes"] if "children" in node]:
        refs[:] = [i-1 if i > pointer else i for i in refs]
    edits = {}
    for name, scene in (("changed", changed), ("added", added), ("removed", removed)):
        data = convert(scene, binary)
        edits[name] = (c.c_int32*(len(data)//4)).from_buffer_copy(data)
    return edits


def identities(p):
    return p[2], p[1035:1035+14*p[9]:14]


def rejected(lib, live, candidate, code, case):
    before = bytes(live)
    assert lib.asset_replace(live, WORDS, candidate, len(candidate)) == code, case
    assert not lib.blood_last_trap_code() and bytes(live) == before, case


def check_reimport(lib, original, visual, trial, edits, beacon):
    original_bytes = bytes(original)
    live = (c.c_int32*WORDS)()
    live[-1] = 123
    rejected(lib, live, original, 13, "dirty tail with zero header")
    live[-1] = 0
    replace(lib, live, original)
    rejected(lib, live, beacon, 5, "unrelated beacon scene")
    beacon_live = (c.c_int32*WORDS)()
    replace(lib, beacon_live, beacon)
    beacon_image = render(lib, beacon_live)
    live[len(original):] = [123]*(WORDS-len(original))
    live[len(original)-1] = -1
    rejected(lib, live, visual, 13, "invalid live index")
    live[len(original)-1] = original[-1]
    support, draws = identities(original)
    expected = {"changed": draws[:-1]+[41], "added": draws+[41], "removed": draws[:-1]}
    for name, candidate in edits.items():
        assert lib.asset_validate(candidate, len(candidate)) == 0, name
        assert identities(candidate) == (support, expected[name]), name
        rejected(lib, live, candidate, 5, name)
    for i, value, code in [(0,1,1), (1,1,1), (2,-1,2), (9,64,3), (11,1<<24,4),
                           (1049,10,5), (1037,0,6), (1036,9999,7), (1133,999,8),
                           (1137,999999,9), (-1,100,10), (-1,-1,10), (10,3,11)]:
        bad = type(original).from_buffer_copy(original)
        bad[i] = value
        rejected(lib, live, bad, code, i)
    first = render(lib, live)

    def rgb(image, x, y):
        start = (640*y+x)*4
        return image[start:start+3].hex()

    assert rgb(first,187,106) == "b09cfa" and rgb(first,430,354) == "ec6351"
    assert rgb(beacon_image,240,60) == "dc462e"  # roof
    assert rgb(beacon_image,240,80) == "a38d31"  # lamp
    assert rgb(beacon_image,380,240) == "76f1df"  # arrow

    def run(scene, landing, top, *, support=90, swap=False):
        state = (c.c_int32*4)(0,36000,0,0)
        history = []
        for tick in range(1,601):
            if swap and tick == 13:
                replace(lib, scene, visual)
                assert first != render(lib, scene)
            assert lib.asset_step(scene, scene[1], state, 4)
            expected = ([tick,36000-50*tick*(tick+1),-100*tick,0] if tick < landing else [tick,top,0,support])
            assert state[:] == expected, tick
            history.append(state[:])
        return history

    baseline = run(original, 27, 0)
    revised = run(live, 27, 0, swap=True)
    assert revised == baseline
    assert live[:len(visual)] == visual[:]
    assert identities(live) == identities(trial) == identities(original)
    assert live[:3] == trial[:3] and live[9:len(visual)] == trial[9:]
    rejected(lib, live, trial, 14, "collision only")
    before = bytes(live)
    fresh = (c.c_int32*WORDS)()
    replace(lib, fresh, trial)
    assert fresh[:len(trial)] == trial[:]
    approved = run(fresh, 23, 9000)
    assert approved != baseline
    landed = run(beacon_live, 27, 0, support=190)
    assert bytes(original) == original_bytes and bytes(live) == before
    return [baseline, revised, approved, landed], beacon_image


if __name__ == "__main__":
    out = Path(sys.argv[1])
    original, visual, trial = [pack(out/(name+".pack")) for name in ("original", "visual", "trial")]
    check_export(out, original, visual, trial)
    beacon = pack(out/"beacon.pack")
    check_beacon_export(out, beacon)
    _, pixels = check_reimport(load(out), original, visual, trial, identity_edits(out), beacon)
    check_preview(out, pixels)
    print("Reimport, hostile GLB/pack, parcel and beacon landmarks and all 600 ticks passed")
