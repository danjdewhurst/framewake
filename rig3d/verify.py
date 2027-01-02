"""Compare the importer and its poses with what Blender itself made of the file."""

import json
from math import dist
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "lamplighter.glb"
OTHER = HERE / "ferryman.glb"
BLENDER = json.loads((HERE / "blender.json").read_bytes())
UNITS = 36_000


def run(*args, code=0):
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, timeout=60)
    assert done.returncode == code, (args, done.returncode, done.stderr)
    return done.stdout if code == 0 else done.stderr


def poses(probe, pack, *args):
    return [json.loads(line) for line in run(probe, pack, *args).splitlines()]


def compare(probe, pack, names):
    """Joints, points and bounds of each pose that Blender wrote down."""
    wanted = [(clip, int(tick)) for clip, ticks in BLENDER["clips"].items() for tick in ticks]
    still, *shown = poses(probe, pack, *(x for pair in wanted for x in pair))
    # The export sorts the points by material, so find them by where they rest.
    places = {}
    for i, p in enumerate(still["points"]):
        places.setdefault(tuple(round(c, 3) for c in p), []).append(i)

    def near(p):
        r = [round(c, 3) for c in p]
        found = [i for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
                 for i in places.get((round(r[0] + x / 1000, 3), round(r[1] + y / 1000, 3), round(r[2] + z / 1000, 3)), [])]
        return [i for i in found if dist(still["points"][i], p) < 2e-5]

    same = [near(p) for p in BLENDER["rest"]["vertices"]]
    assert all(same) and len(same) > 600
    worst = {"joints": 0, "points": 0, "bounds": 0}
    for pose, mine in [(BLENDER["rest"], still)] + [(BLENDER["clips"][c][str(t)], s) for (c, t), s in zip(wanted, shown)]:
        ahead = mine["travel"] / UNITS
        for name, m in pose["joints"].items():
            own = mine["joints"][names.index(name)]
            own = own[:11] + [own[11] + ahead]
            worst["joints"] = max(worst["joints"], *(abs(a - b) for a, b in zip(m, own)))
        for k in range(2):
            own = mine["bounds"][k]
            worst["bounds"] = max(worst["bounds"], *(abs(a - b) for a, b in zip(pose["bounds"][k], [own[0], own[1], own[2] + ahead])))
        for p, rows in zip(pose.get("vertices", []), same):
            # Two points can rest in one place, so take the nearer one.
            worst["points"] = max(worst["points"], min(dist(p, [q[0], q[1], q[2] + ahead]) for q in (mine["points"][i] for i in rows)))
    print(f"{len(wanted) + 1} poses against Blender, largest difference:", ", ".join(f"{k} {v:.1e}" for k, v in worst.items()))
    assert worst["joints"] < 2e-5 and worst["points"] < 3e-5 and worst["bounds"] < 2e-5, worst


def feet(probe, pack, names, soles=("foot.L", "foot.R"), ankle=.0805, paces=((640, .01), (1680, .01), (320, .03), (1160, .02))):
    """A foot that carries the character stays where it is on the ground."""
    for speed, limit in paces:
        rows = poses(probe, pack, "walk", speed)
        slips = []
        for foot in soles:
            row = names.index(foot)
            down = None
            for r in rows:
                x, y, z = r["places"][row]
                z += r["travel"] / UNITS
                # The ankle is above the sole by what the rig has there.
                if y > ankle:
                    down = None
                    continue
                down = down or [z, z]
                down = [min(down[0], z), max(down[1], z)]
                slips.append(down[1] - down[0])
        assert len(slips) > 20, (speed, len(slips))
        print(f"{speed * 60 / UNITS:.2f} m/s: a foot on the ground slides at most {1000 * max(slips):.1f} mm in {len(slips)} ticks")
        assert max(slips) < limit, (speed, max(slips))


def longer(blob, old, new):
    """The same GLB with another text in its JSON."""
    size = int.from_bytes(blob[12:16], "little")
    text = blob[20:20 + size].replace(old, new, 1)
    text += b" " * (-len(text) % 4)
    rest = blob[20 + size:]
    return b"".join([blob[:8], (20 + len(text) + len(rest)).to_bytes(4, "little"), len(text).to_bytes(4, "little"), blob[16:20], text, rest])


def publish(rig, where):
    """A file that is no good leaves the pack of the game as it is."""
    pack = where / "walker.fwc"
    assert json.loads(run(rig, "build", SOURCE, pack))["publication"]["state"] == "created"
    first = pack.read_bytes()
    blob = SOURCE.read_bytes()
    for name, old, new, why in [
            ("circle", b'"name":"head"', b'"name":"neck"', "name of another"),
            ("loop", b'"fw_loop":true', b'"fw_loop":null', "extras"),
            ("licence", b'"fw_licence"', b'"no_licence"', "fw_licence"),
            ("weight", b'"WEIGHTS_0"', b'"WEIGHTS_1"', "not supported")]:
        assert old in blob
        bad = where / f"{name}.glb"
        bad.write_bytes(blob.replace(old, new, 1))
        assert why in run(rig, "build", bad, pack, code=1)
        assert pack.read_bytes() == first and not list(where.glob("*.previous.*"))
    for name, old, new, why in [
            ("skeleton", b'"skins":[{', b'"skins":[{"skeleton":999,', "a skeleton that is not there"),
            ("shapes", b'"weights":[0,0]', b'"weights":[0,0.5]', "not at zero")]:
        assert old in blob
        bad = where / f"{name}.glb"
        bad.write_bytes(longer(blob, old, new))
        assert why in run(rig, "build", bad, pack, code=1)
        assert pack.read_bytes() == first and not list(where.glob("*.previous.*"))
    assert json.loads(run(rig, "build", SOURCE, pack))["publication"]["state"] == "unchanged"
    other = where / "other.glb"
    other.write_bytes(blob.replace(b'"fw_id":9100', b'"fw_id":9101', 1))
    assert "different project or character" in run(rig, "build", other, pack, code=1)
    newer = where / "newer.glb"
    newer.write_bytes(blob.replace(b'"fw_marks":[25,3]', b'"fw_marks":[24,3]', 1))
    told = json.loads(run(rig, "build", newer, pack))["publication"]
    assert told["state"] == "updated" and Path(told["backup"]).read_bytes() == first and pack.read_bytes() != first
    run(rig, "restore", told["backup"], pack)
    assert pack.read_bytes() == first
    print("Six broken files and another character left the pack as it was. An update kept a backup.")


def fitted(rig, probe, where):
    """The same clips on a taller rig. A map or model that is no good leaves its pack."""
    pack, plan = where / "ferryman.fwc", HERE / "ferryman.json"
    told = json.loads(run(rig, "fit", SOURCE, OTHER, plan, pack))
    names, wanted = told["character"]["joints"], json.loads(plan.read_bytes())
    assert told["publication"]["state"] == "created" and told["character"]["key"]["id"] == wanted["id"]
    assert [k["name"] for k in told["character"]["clips"]] == ["nod", *wanted["clips"]]
    assert all(abs(limb["ratio"] - wanted["scale"]) < .001 and limb["short"] < .0005 for limb in told["fitted"]["limbs"])
    walk, run_ = (next(k for k in told["character"]["clips"] if k["name"] == n) for n in ("walk", "run"))
    ankle = poses(probe, pack, "idle", 0)[0]["places"][names.index("sole_l")][1]
    paces = [(round(k["travel"] / k["ticks"]), .012) for k in (walk, run_)]
    feet(probe, pack, names, ("sole_l", "sole_r"), ankle + .0005, paces)
    first = pack.read_bytes()
    bad = where / "bad.json"
    text = plan.read_bytes()
    for old, new, why in [(b'"calf_l"', b'"knee_l"', "no joint knee_l"), (b'"neck"', b'"tail"', "no joint tail"), (b'"scale": 1.463', b'"scale": 99', "scale"),
                          (b'"greet"', b'"wave"', "no clip wave"), (b'"project"', b'"projects"', "nothing else"),
                          (b'"to": "skull"', b'"to": "satchel"', "satchel hangs on"), (b'"id": 9201', b'"id": 9202, "id": 4294976497', "nothing else"),
                          (b'"id": 9201', b'"id": 4294976497', "at most 4294967295"), (b'"id": 9201', b'"id": 9100', "ID of its own")]:
        assert old in text
        bad.write_bytes(text.replace(old, new))
        assert why in run(rig, "fit", SOURCE, OTHER, bad, pack, code=1)
        assert pack.read_bytes() == first
    model = where / "other.glb"
    model.write_bytes(OTHER.read_bytes().replace(b'"name":"calf_l"', b'"name":"shank_"', 1))
    assert "no joint calf_l" in run(rig, "fit", SOURCE, model, plan, pack, code=1)
    lamp = where / "lamplighter.fwc"
    before = lamp.read_bytes()
    assert "different project or character" in run(rig, "fit", SOURCE, OTHER, plan, lamp, code=1)
    # The low half of this ID is the lamplighter's.
    bad.write_bytes(text.replace(b'"id": 9201', b'"id": %d' % (2**32 + 9100)))
    assert "at most 4294967295" in run(rig, "fit", SOURCE, OTHER, bad, lamp, code=1)
    assert lamp.read_bytes() == before and pack.read_bytes() == first and not list(where.glob("ferryman*.previous.*"))
    assert json.loads(run(rig, "fit", SOURCE, OTHER, plan, pack))["publication"]["state"] == "unchanged"
    print("Ten maps and a model without a bone left the fitted pack as it was. The same files give the same pack.")


def main():
    rig, probe = (Path(a).resolve() for a in sys.argv[1:3])
    with tempfile.TemporaryDirectory() as temporary:
        where = Path(temporary)
        pack = where / "lamplighter.fwc"
        names = json.loads(run(rig, "build", SOURCE, pack))["character"]["joints"]
        compare(probe, pack, names)
        feet(probe, pack, names)
        publish(rig, where)
        fitted(rig, probe, where)


main()
