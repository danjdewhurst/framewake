"""Write a second synthetic character into a new directory. He is longer, his
bones have other names and other places, and he rests with his arms down."""

from math import pi, sin
from pathlib import Path
import sys

from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workshop import ball, begin, chain, dress, points, publish, skeleton, smooth, tube, turn  # noqa: E402

scene, out = begin("Ferryman", 9200, "Ferryman · original mesh and rig")

HIP, KNEE, ANKLE, SIDE = .88, .46, .09, .115
NECK, SHOULDER, ARM, UPPER, LOWER = 1.48, 1.40, .20, .30, .28
DOWN = {s: Vector((s * .64, 0, -.7683749)) for s in (1, -1)}
BONES = [
    ("base", None, (0, 0, 0), (0, .2, 0)),
    ("pelvis", "base", (0, 0, HIP), (0, 0, 1.02)),
    ("belly", "pelvis", (0, 0, 1.02), (0, 0, 1.18)),
    ("ribs", "belly", (0, 0, 1.18), (0, 0, 1.46)),
    ("skull", "ribs", (0, 0, NECK), (0, 0, 1.80)),
    ("satchel", "pelvis", (-.19, .02, .98), (-.21, .02, .74)),
]
for tag, s in (("l", 1), ("r", -1)):
    top = Vector((s * ARM, 0, SHOULDER))
    elbow = top + DOWN[s] * UPPER
    wrist = elbow + DOWN[s] * LOWER
    BONES += [
        (f"collar_{tag}", "ribs", (s * .04, 0, SHOULDER), tuple(top)),
        (f"upper_arm_{tag}", f"collar_{tag}", tuple(top), tuple(elbow)),
        (f"lower_arm_{tag}", f"upper_arm_{tag}", tuple(elbow), tuple(wrist)),
        (f"palm_{tag}", f"lower_arm_{tag}", tuple(wrist), tuple(wrist + DOWN[s] * .1)),
        (f"thigh_{tag}", "pelvis", (s * SIDE, 0, HIP), (s * SIDE, -.006, KNEE)),
        (f"calf_{tag}", f"thigh_{tag}", (s * SIDE, -.006, KNEE), (s * SIDE, 0, ANKLE)),
        (f"sole_{tag}", f"calf_{tag}", (s * SIDE, 0, ANKLE), (s * SIDE, -.18, .03)),
    ]
figure = skeleton(scene, "Ferryman", BONES)

OILSKIN, SKIN, TROUSERS, BOOT, INK, BEARD, LEATHER = range(7)
body = [("pelvis", 0, 0), ("belly", 1.02, .05), ("ribs", 1.18, .06)]
tube([((0, 0, z), (w, 0, 0), (0, d, 0), z) for z, w, d in (
    (.77, .232, .196), (.82, .222, .178), (.88, .206, .156), (.94, .184, .136), (1.02, .168, .126), (1.10, .168, .124),
    (1.18, .176, .126), (1.26, .186, .130), (1.34, .188, .126), (1.40, .168, .108), (1.45, .100, .080), (1.47, .07, .066))],
     20, OILSKIN, lambda z: chain(z, body))
tube([((0, 0, z), (w, 0, 0), (0, w, 0), z) for z, w in ((1.45, .052), (1.49, .052), (1.54, .052))], 12, SKIN, lambda z: chain(z, [("ribs", 0, 0), ("skull", 1.48, .02)]))
ball((0, 0, 1.64), (.112, .12, .145), SKIN, "skull", 10, 18)
ball((0, -.126, 1.645), (.02, .03, .024), SKIN, "skull", 5, 8)
ball((0, -.072, 1.555), (.094, .070, .098), BEARD, "skull", 8, 14)
# A hat with a wide brim.
tube([((0, .004, z), (w, 0, 0), (0, w * 1.04, 0), 0) for z, w in ((1.702, .225), (1.712, .232), (1.722, .205), (1.728, .128), (1.79, .118), (1.825, .085), (1.832, .03))], 20, LEATHER, lambda t: {"skull": 1})
blink = {}
for s in (1, -1):
    for i in ball((s * .042, -.113, 1.668), (.013, .012, .018), INK, "skull", 6, 10):
        blink[i] = Vector((0, 0, (1.663 - points[i].z) * .88))
for tag, s in (("l", 1), ("r", -1)):
    top, way = Vector((s * ARM, 0, SHOULDER)), DOWN[s]
    side = way.cross(Vector((0, 1, 0)))
    stops = [("ribs", -.2, 0), (f"upper_arm_{tag}", -.01, .035), (f"lower_arm_{tag}", UPPER, .045), (f"palm_{tag}", UPPER + LOWER, .02)]
    tube([(tuple(top + way * t), (0, w, 0), tuple(side * w), t) for t, w in (
        (-.07, .050), (-.03, .064), (.03, .066), (.10, .060), (.18, .056), (.25, .054), (.30, .054), (.35, .053),
        (.42, .051), (.49, .053), (.555, .060))], 12, OILSKIN, lambda t, stops=stops: chain(t, stops))
    # A wrist, so that a hand that bends stays on its arm.
    tube([(tuple(top + way * t), (0, .034, 0), tuple(side * .034), t) for t in (.52, .575, .61)], 12, SKIN, lambda t, stops=stops: chain(t, stops))
    hand = top + way * (UPPER + LOWER + .045)
    ball(tuple(hand), (.042, .046, .058), SKIN, f"palm_{tag}", 7, 10)
    ball((hand.x, -.046, hand.z + .018), (.017, .026, .017), SKIN, f"palm_{tag}", 5, 8)
    stops = [(f"thigh_{tag}", 0, 0), (f"calf_{tag}", HIP - KNEE, .05), (f"sole_{tag}", HIP - ANKLE, .025)]
    tube([((s * SIDE, 0, HIP - t), (-w, 0, 0), (0, w, 0), t) for t, w in (
        (.02, .064), (.10, .070), (.20, .070), (.30, .066), (.36, .063), (.40, .062), (.44, .062), (.50, .062), (.58, .060))],
         12, TROUSERS, lambda t, stops=stops: chain(t, stops))
    tube([((s * SIDE, 0, HIP - t), (-w, 0, 0), (0, w, 0), t) for t, w in ((.52, .070), (.55, .074), (.64, .070), (.72, .066), (.78, .068))],
         12, BOOT, lambda t, stops=stops: chain(t, stops))
    tube([((s * SIDE, y, h / 2 + .004), (-w, 0, 0), (0, 0, h / 2), 0) for y, w, h in (
        (.085, .045, .09), (.065, .062, .13), (0, .068, .15), (-.06, .068, .12), (-.14, .066, .085), (-.195, .052, .065), (-.215, .03, .04))],
         12, BOOT, lambda t, tag=tag: {f"sole_{tag}": 1})
# A bag at his right side, on a strap.
ball((-.262, .02, .80), (.045, .11, .10), LEATHER, "satchel", 8, 12)

skin = dress(scene, figure, [
    ("Oilskin", (.62, .33, .045), 0), ("Skin", (.58, .27, .16), 0), ("Trousers", (.05, .07, .095), 0), ("Boots", (.018, .04, .038), 0),
    ("Ink", (.012, .014, .02), 0), ("Beard", (.60, .58, .54), 0), ("Leather", (.13, .055, .025), 0),
], [("blink", blink)])


def nod(tick):
    """His own clip: a bow with a hand on the hat."""
    up = smooth(tick / 16) * smooth((60 - tick) / 16)
    out = {"belly": (turn(.16 * up), None), "ribs": (turn(.14 * up), None), "skull": (turn(.20 * up), None)}
    for tag, s in (("l", 1), ("r", -1)):
        out[f"upper_arm_{tag}"] = (turn(0, s * .42, 0), None)
    lift = Vector(DOWN[-1]).rotation_difference(Vector((-.62, -.45, .64)))
    fold = Vector(DOWN[-1]).rotation_difference(Vector((.28, .30, .91)))
    out["upper_arm_r"] = (turn(0, -.42, 0).slerp(lift, up), None)
    out["lower_arm_r"] = (turn().slerp(lift.inverted() @ fold, up), None)
    return out, {"blink": sin(pi * smooth((tick - 20) / 20))}


publish(scene, figure, skin, [("nod", 60, False, False, [22, 6], nod)], out / "ferryman.glb")
