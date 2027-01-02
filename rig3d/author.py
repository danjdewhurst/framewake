"""Write a synthetic Blender character and its reference poses into a new directory."""

from math import acos, atan2, cos, pi, sin, sqrt, tau
from pathlib import Path
import sys

from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workshop import ball, begin, chain, dress, points, publish, skeleton, smooth, tube, turn  # noqa: E402

scene, out = begin("Lamplighter", 9100, "Lamplighter · original mesh, rig and clips")

# Blender is Z-up. The character looks along -Y, so its left is +X. The export
# turns that into Y up and a look along +Z.
HIP, KNEE, ANKLE, SIDE = .62, .345, .08, .105
SHOULDER, ELBOW, WRIST, ARM = .93, .93, .93, .17
BONES = [
    # name, parent, head, tail
    ("root", None, (0, 0, 0), (0, 0, .2)),
    ("hips", "root", (0, 0, HIP), (0, 0, .72)),
    ("spine", "hips", (0, 0, .72), (0, 0, .84)),
    ("chest", "spine", (0, 0, .84), (0, 0, .98)),
    ("neck", "chest", (0, 0, .98), (0, 0, 1.04)),
    ("head", "neck", (0, 0, 1.04), (0, 0, 1.4)),
]
for tag, s in (("L", 1), ("R", -1)):
    BONES += [
        (f"arm.{tag}", "chest", (s * ARM, 0, SHOULDER), (s * .36, 0, ELBOW)),
        (f"forearm.{tag}", f"arm.{tag}", (s * .36, 0, ELBOW), (s * .53, 0, WRIST)),
        (f"hand.{tag}", f"forearm.{tag}", (s * .53, 0, WRIST), (s * .62, 0, WRIST)),
        (f"thigh.{tag}", "hips", (s * SIDE, 0, HIP), (s * SIDE, -.002, KNEE)),
        (f"shin.{tag}", f"thigh.{tag}", (s * SIDE, -.002, KNEE), (s * SIDE, 0, ANKLE)),
        (f"foot.{tag}", f"shin.{tag}", (s * SIDE, 0, ANKLE), (s * SIDE, -.14, .03)),
    ]

figure = skeleton(scene, "Lamplighter", BONES)
blink, grin = {}, {}
COAT, SKIN, TROUSERS, BOOT, INK, LAMP, SCARF = range(7)
body = [("hips", 0, 0), ("spine", .72, .05), ("chest", .84, .05), ("neck", .985, .025)]
tube([((0, 0, z), (w, 0, 0), (0, d, 0), z) for z, w, d in (
    (.50, .212, .175), (.56, .202, .165), (.62, .186, .148), (.68, .172, .134), (.74, .162, .124), (.80, .160, .122),
    (.86, .166, .124), (.91, .166, .120), (.95, .138, .104), (.98, .082, .074))], 20, COAT, lambda z: chain(z, body))
tube([((0, 0, z), (w, 0, 0), (0, w, 0), z) for z, w in ((.965, .05), (1.0, .05), (1.05, .05))], 12, SKIN, lambda z: chain(z, [("neck", 0, 0), ("head", 1.03, .02)]))
tube([((0, 0, z), (w, 0, 0), (0, w * .92, 0), z) for z, w in ((.945, .09), (.955, .118), (.985, .126), (1.015, .112), (1.022, .08))], 16, SCARF, lambda z: {"neck": .5, "chest": .5})
ball((0, 0, 1.2), (.172, .16, .175), SKIN, "head", 10, 18)
# A cap with a peak.
tube([((0, .008, z), (w, 0, 0), (0, w * .95, 0), 0) for z, w in ((1.235, .183), (1.25, .188), (1.30, .186), (1.345, .158), (1.375, .10), (1.385, .04))], 18, COAT, lambda t: {"head": 1})
tube([((0, -.168 - .03 * r, 1.243 - .006 * r), (.12 - .04 * r, 0, 0), (0, 0, .009), 0) for r in range(3)], 10, COAT, lambda t: {"head": 1})
for s in (1, -1):
    for i in ball((s * .062, -.147, 1.195), (.018, .012, .03), INK, "head", 6, 10):
        blink[i] = Vector((0, 0, (1.187 - points[i].z) * .88))
for i in ball((0, -.157, 1.118), (.034, .008, .0065), INK, "head", 6, 12):
    off = points[i] - Vector((0, -.157, 1.118))
    grin[i] = Vector((off.x * .5, 0, off.z * 2.2 + .016 * (off.x / .034) ** 2))
for tag, s in (("L", 1), ("R", -1)):
    stops = [("chest", 0, 0), (f"arm.{tag}", .165, .035), (f"forearm.{tag}", .36, .045), (f"hand.{tag}", .53, .02)]
    tube([((s * x, 0, SHOULDER), (0, s * w, 0), (0, 0, w), x) for x, w in (
        (.105, .050), (.145, .062), (.19, .063), (.24, .058), (.29, .055), (.325, .054), (.36, .054), (.395, .053),
        (.43, .052), (.48, .056), (.515, .060))], 12, COAT, lambda x, stops=stops: chain(x, stops))
    ball((s * .565, 0, WRIST), (.052, .04, .038), SKIN, f"hand.{tag}", 7, 10)
    ball((s * .56, -.042, WRIST + .006), (.018, .024, .016), SKIN, f"hand.{tag}", 5, 8)
    stops = [(f"thigh.{tag}", 0, 0), (f"shin.{tag}", HIP - KNEE, .05), (f"foot.{tag}", HIP - ANKLE, .025)]
    tube([((s * SIDE, 0, HIP - t), (-s * w, 0, 0), (0, w, 0), t) for t, w in (
        (.02, .080), (.08, .078), (.15, .072), (.21, .067), (.245, .065), (.275, .064), (.305, .064), (.35, .066),
        (.42, .068), (.49, .066))], 12, TROUSERS, lambda t, stops=stops: chain(t, stops))
    tube([((s * SIDE, y, h / 2 + .004), (-s * w, 0, 0), (0, 0, h / 2), 0) for y, w, h in (
        (.075, .045, .09), (.055, .062, .125), (0, .066, .135), (-.05, .066, .11), (-.11, .064, .078), (-.155, .05, .06), (-.17, .03, .04))], 12, BOOT, lambda t, tag=tag: {f"foot.{tag}": 1})
# A lantern in the right hand, on a short hook.
tube([((-.60, 0, z), (w, 0, 0), (0, w, 0), 0) for z, w in ((.895, .006), (.84, .006), (.835, .03), (.825, .042))], 8, INK, lambda t: {"hand.R": 1})
tube([((-.60, 0, z), (w, 0, 0), (0, w, 0), 0) for z, w in ((.825, .034), (.78, .04), (.735, .034))], 8, LAMP, lambda t: {"hand.R": 1})
tube([((-.60, 0, z), (w, 0, 0), (0, w, 0), 0) for z, w in ((.735, .042), (.722, .042))], 8, INK, lambda t: {"hand.R": 1})

skin = dress(scene, figure, [
    ("Coat", (.030, .125, .165), 0), ("Skin", (.72, .36, .22), 0), ("Trousers", (.085, .075, .115), 0),
    ("Boots", (.042, .026, .022), 0), ("Ink", (.012, .014, .02), 0), ("Lamp", (1, .62, .17), 1), ("Scarf", (.78, .16, .06), 0),
], [("blink", blink), ("grin", grin)])


def leg(y, z, dip):
    """Turn thigh, shin and foot so that the ankle is at (y, z), with the sole flat."""
    a, b = HIP - KNEE, KNEE - ANKLE
    down, back = HIP - dip - z, y
    reach = min(sqrt(down * down + back * back), (a + b) * .9995)
    knee = pi - acos((a * a + b * b - reach * reach) / (2 * a * b))
    lean = atan2(back, down) - acos((a * a + reach * reach - b * b) / (2 * a * reach))
    return lean, knee


def gait(length, stride, stance, lift, dip, bob, swing, lean, bend):
    """Poses of one cycle. A foot on the ground stands still in the world."""
    def pose(tick):
        phase = tick / length
        out = {"root": (turn(), Vector((0, -stride * phase, 0)))}
        sway = sin(tau * phase)
        drop = dip + bob * cos(2 * tau * phase)
        out["hips"] = (turn(lean * .4, .03 * sway, .10 * sway), Vector((.012 * sway, 0, -drop)))
        out["spine"] = (turn(lean * .3, -.03 * sway, -.10 * sway), None)
        out["chest"] = (turn(lean * .3, 0, -.12 * sway), None)
        out["neck"] = (turn(-lean * .5, 0, .06 * sway), None)
        out["head"] = (turn(-lean * .5, 0, .06 * sway), None)
        for tag, s, offset in (("L", 1, 0), ("R", -1, .5)):
            p = (phase + offset) % 1
            half = stride * stance / 2
            if p < stance:
                y, z, tilt = -half + 2 * half * p / stance, ANKLE, 0
            else:
                q = (p - stance) / (1 - stance)
                y, z, tilt = half - 2 * half * smooth(q), ANKLE + lift * sin(pi * q), .9 * sin(pi * q) * (1 - q)
            thigh, shin = leg(y, z, drop)
            # The hips turn. Take that out again, so the foot goes where it should.
            undo = out["hips"][0].inverted()
            hang = Vector((s * SIDE, 0, 0))
            shift = out["hips"][0] @ hang - hang + Vector((.012 * sway, 0, 0))
            out[f"thigh.{tag}"] = (undo @ turn(thigh), None)
            out[f"shin.{tag}"] = (turn(shin), None)
            out[f"foot.{tag}"] = (turn(tilt - thigh - shin), None)
            wave = s * sin(tau * (phase + .25)) * swing
            out[f"arm.{tag}"] = (turn(wave, s * 1.22, 0), None)
            out[f"forearm.{tag}"] = (turn(0, 0, -s * bend), None)
        return out, {}
    return pose


def idle(tick):
    a = sin(tau * tick / 120)
    thigh, shin = leg(0, ANKLE, .006 + .004 * a)
    out = {"root": (turn(), Vector()), "hips": (turn(), Vector((0, 0, -.006 - .004 * a))), "spine": (turn(.012 * a), None),
           "chest": (turn(-.02 * a), None), "neck": (turn(), None), "head": (turn(.015 * a, 0, .10 * sin(tau * tick / 120 + .6)), None)}
    for tag, s in (("L", 1), ("R", -1)):
        out[f"thigh.{tag}"], out[f"shin.{tag}"], out[f"foot.{tag}"] = (turn(thigh), None), (turn(shin), None), (turn(-thigh - shin), None)
        out[f"arm.{tag}"] = (turn(.05, s * (1.24 + .02 * a), 0), None)
        out[f"forearm.{tag}"] = (turn(0, 0, -s * .28), None)
    near = abs(tick - 84)
    return out, {"blink": smooth(1 - near / 5)}


def greet(tick):
    """Raise the lamp in the right hand, ahead and up. The rest keeps its stand."""
    out, _ = idle(0)
    up = smooth(tick / 14) * smooth((72 - tick) / 14)
    sway = sin(tau * (tick - 14) / 22) * smooth((tick - 10) / 8) * smooth((66 - tick) / 8)
    # The arm points along -X at rest.
    high = Vector((-1, 0, 0)).rotation_difference(Vector((-.3, -.62, .72 + .1 * sway)))
    out["arm.R"] = (out["arm.R"][0].slerp(high, up), None)
    out["forearm.R"] = (turn(0, 0, .28 * (1 - up) + .1 * up), None)
    out["chest"] = (turn(0, -.07 * up, 0), None)
    out["head"] = (turn(0, -.10 * up, .10 * sin(.6)), None)
    return out, {"grin": up}


def hop(tick):
    """A leap of 1.2 m with both feet."""
    t = min(max((tick - 12) / 24, 0), 1)
    bend = .10 * smooth(tick / 10) * smooth((15 - tick) / 5) + .10 * smooth((tick - 34) / 4) * smooth((50 - tick) / 12)
    height = .30 * 4 * t * (1 - t)
    tuck = .09 * sin(pi * t)
    out, _ = idle(0)
    out["root"] = (turn(), Vector((0, -1.2 * t, 0)))
    out["hips"] = (turn(-bend * 1.6), Vector((0, bend * .25, height - bend - .01)))
    out["spine"], out["chest"] = (turn(bend * 2.2), None), (turn(bend * 2.2), None)
    for tag, s in (("L", 1), ("R", -1)):
        thigh, shin = leg(-bend * .25, ANKLE + tuck, bend + .01)
        out[f"thigh.{tag}"] = (turn(bend * 1.6 + thigh), None)
        out[f"shin.{tag}"], out[f"foot.{tag}"] = (turn(shin), None), (turn(-thigh - shin + .5 * sin(pi * t)), None)
        out[f"arm.{tag}"] = (turn(7 * bend - 1.1 * sin(pi * t), s * (1.24 - .5 * sin(pi * t)), 0), None)
        out[f"forearm.{tag}"] = (turn(0, 0, -s * .5), None)
    return out, {"grin": sin(pi * t)}


CLIPS = [
    # name, last tick, loop, travel, marks as tick and event, poses
    ("idle", 120, True, False, [], idle),
    ("walk", 36, True, True, [0, 1, 18, 2], gait(36, .64, .6, .07, .045, .008, .42, .06, .45)),
    ("run", 24, True, True, [0, 1, 12, 2], gait(24, 1.12, .34, .15, .06, .02, .95, .28, 1.35)),
    ("greet", 72, False, False, [25, 3], greet),
    ("hop", 50, False, True, [12, 4, 36, 5], hop),
]
publish(scene, figure, skin, CLIPS, out / "lamplighter.glb", out / "blender.json")
