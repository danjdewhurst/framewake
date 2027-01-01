"""Write a synthetic Blender character and its reference poses into a new directory."""

import json
from math import acos, atan2, cos, pi, sin, sqrt, tau
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

if (__name__ != "__main__" or not bpy.app.background or bpy.data.filepath or
        "--factory-startup" not in sys.argv or sys.argv[-2] != "--"):
    raise SystemExit("Use blender --background --factory-startup --python author.py -- NEW_DIRECTORY")
out = Path(sys.argv[-1]).resolve()
out.mkdir()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = "Lamplighter"
scene.render.fps = 60
scene["fw_project"] = 720
scene["fw_id"] = 9100
scene["fw_source"] = "Lamplighter · original mesh, rig and clips"
scene["fw_licence"] = "MIT"
scene["fw_credit"] = "Framewake contributors"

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

frame = bpy.data.armatures.new("Frame")
figure = bpy.data.objects.new("Lamplighter", frame)
scene.collection.objects.link(figure)
bpy.context.view_layer.objects.active = figure
bpy.ops.object.mode_set(mode="EDIT")
for name, parent, head, tail in BONES:
    bone = frame.edit_bones.new(name)
    bone.head, bone.tail = head, tail
    if parent:
        bone.parent = frame.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")

# One mesh. Each part adds rings of points, faces, a material and the joints
# that move each point.
points, faces, paint, pull, blink, grin = [], [], [], [], {}, {}


def smooth(x):
    x = min(max(x, 0), 1)
    return x * x * (3 - 2 * x)


def chain(t, stops):
    """Two neighbours of a chain share the points around their joint."""
    for (name, at, width), (after, _, _) in zip(stops, stops[1:] + [(None, 9, 0)]):
        edge = stops[[s[0] for s in stops].index(name) + 1][1] if after else 9
        reach = stops[[s[0] for s in stops].index(name) + 1][2] if after else 0
        if not after or t < edge - reach:
            return {name: 1}
        if t <= edge + reach:
            w = smooth((t - edge + reach) / (2 * reach))
            return {name: 1 - w, after: w}


def tube(rings, sides, colour, joints):
    """Rings of (centre, across, along, t). Both ends are closed."""
    first = len(points)
    for centre, u, v, t in rings:
        for k in range(sides):
            a = tau * (k + .5) / sides
            points.append(Vector(centre) + cos(a) * Vector(u) + sin(a) * Vector(v))
            pull.append(joints(t))
    for r in range(len(rings) - 1):
        for k in range(sides):
            a, b = first + r * sides + k, first + r * sides + (k + 1) % sides
            faces.append((a, b, b + sides, a + sides))
            paint.append(colour)
    for r, turn in ((0, -1), (len(rings) - 1, 1)):
        ring = [first + r * sides + k for k in range(sides)][::turn]
        middle = len(points)
        points.append(sum((points[i] for i in ring), Vector()) / sides)
        pull.append(pull[ring[0]])
        for k in range(sides):
            faces.append((ring[k], ring[(k + 1) % sides], middle))
            paint.append(colour)
    return range(first, len(points))


def ball(centre, size, colour, joint, rings=8, sides=14):
    x, y, z = size
    return tube([((centre[0], centre[1], centre[2] - z * cos(pi * (r + .35) / (rings - .3))),
                  (x * sin(pi * (r + .35) / (rings - .3)), 0, 0), (0, y * sin(pi * (r + .35) / (rings - .3)), 0), 0)
                 for r in range(rings)], sides, colour, lambda t: {joint: 1})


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

mesh = bpy.data.meshes.new("Body")
mesh.from_pydata([tuple(p) for p in points], [], faces)
skin = bpy.data.objects.new("Body", mesh)
scene.collection.objects.link(skin)
skin.parent = figure
for key, (name, colour, glow) in enumerate([
        ("Coat", (.030, .125, .165), 0), ("Skin", (.72, .36, .22), 0), ("Trousers", (.085, .075, .115), 0),
        ("Boots", (.042, .026, .022), 0), ("Ink", (.012, .014, .02), 0), ("Lamp", (1, .62, .17), 1), ("Scarf", (.78, .16, .06), 0)]):
    material = bpy.data.materials.new(name)
    material["fw_id"] = 101 + key
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Metallic"].default_value = 0
    shader.inputs["Roughness"].default_value = .8
    if glow:
        shader.inputs["Emission Color"].default_value = (*colour, 1)
        shader.inputs["Emission Strength"].default_value = 1
    mesh.materials.append(material)
for polygon, colour in zip(mesh.polygons, paint):
    polygon.material_index = colour
    polygon.use_smooth = True
groups = {name: skin.vertex_groups.new(name=name) for name, *_ in BONES}
for i, weights in enumerate(pull):
    for name, w in weights.items():
        if w > 0:
            groups[name].add([i], w, "REPLACE")
skin.shape_key_add(name="Basis")
for name, offsets in (("blink", blink), ("grin", grin)):
    shape = skin.shape_key_add(name=name)
    for i, d in offsets.items():
        shape.data[i].co = points[i] + d
skin.modifiers.new("Frame", "ARMATURE").object = figure
mesh.update()

rest = {b.name: b.matrix_local.to_quaternion() for b in frame.bones}


def turn(x=0, y=0, z=0):
    return Euler((x, y, z)).to_quaternion()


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
figure.rotation_mode = "XYZ"
for bone in figure.pose.bones:
    bone.rotation_mode = "QUATERNION"
keys = skin.data.shape_keys
reference = {}
basis = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))


def evaluated(points):
    """What Blender itself makes of the pose, in the export's axes."""
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    joints = {}
    for bone in figure.evaluated_get(graph).pose.bones:
        # A bone's own axes turn with the export, so only what it does to the
        # rest pose can be compared.
        m = basis @ bone.matrix @ bone.bone.matrix_local.inverted() @ basis.transposed()
        joints[bone.name] = [round(m[row][col], 7) for col in range(4) for row in range(3)]
    shape = skin.evaluated_get(graph).to_mesh()
    moved = [[round(c, 6) for c in (v.co.x, v.co.z, -v.co.y)] for v in shape.vertices]
    found = {"joints": joints, "bounds": [[f(c) for c in zip(*moved)] for f in (min, max)]}
    # A third of the points, to a hundredth of a millimetre, shows each part.
    return {**found, "vertices": [[round(c, 5) for c in p] for p in moved[::3]]} if points else found


for name, last, loop, travel, marks, pose in CLIPS:
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    action["fw_loop"] = loop
    action["fw_travel"] = travel
    if marks:
        action["fw_marks"] = marks
    for target in (figure, keys):
        target.animation_data_create().action = action
    before = {}
    for tick in range(last + 1):
        turns, shapes = pose(tick)
        for bone in figure.pose.bones:
            q, t = turns.get(bone.name, (turn(), None))
            r = rest[bone.name]
            local = r.inverted() @ q @ r
            if bone.name in before and before[bone.name].dot(local) < 0:
                local.negate()
            before[bone.name] = local
            bone.rotation_quaternion = local
            bone.keyframe_insert("rotation_quaternion", frame=tick)
            if t is not None:
                bone.location = r.inverted() @ t
                bone.keyframe_insert("location", frame=tick)
        for shape in keys.key_blocks[1:]:
            shape.value = shapes.get(shape.name, 0)
            shape.keyframe_insert("value", frame=tick)
    for curve in [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"
    reference[name] = {}
    for tick in sorted({0, last // 4, last // 2, last * 7 // 10, last}):
        scene.frame_set(tick)
        reference[name][tick] = evaluated(tick == last * 7 // 10)
for target in (figure, keys):
    data = target.animation_data
    data.action = None
    # Blender exports a clip of a mesh's shapes only from a track, as Push Down
    # in the Action Editor makes it.
    for name, *_ in CLIPS:
        track = data.nla_tracks.new()
        track.name = name
        strip = track.strips.new(name, 0, bpy.data.actions[name])
        strip.action_slot = next(x for x in strip.action.slots if x.target_id_type == target.id_type)
        track.mute = True
for bone in figure.pose.bones:
    bone.matrix_basis = Matrix()
for shape in keys.key_blocks[1:]:
    shape.value = 0
scene.frame_set(0)
still = evaluated(True)
(out / "blender.json").write_text(json.dumps({"rest": still, "clips": reference}, separators=(",", ":")) + "\n")
status = bpy.ops.export_scene.gltf(
    filepath=str(out / "lamplighter.glb"), export_format="GLB", export_yup=True, export_extras=True, export_normals=True,
    export_texcoords=False, export_tangents=False, export_materials="EXPORT", export_cameras=False, export_lights=False,
    export_skins=True, export_influence_nb=4, export_morph=True, export_morph_normal=True, export_morph_tangent=False,
    export_try_sparse_sk=False, export_animations=True, export_animation_mode="ACTIONS", export_force_sampling=True,
    export_optimize_animation_size=True, export_anim_single_armature=True, export_reset_pose_bones=True)
assert status == {"FINISHED"}
print("Lamplighter export:", len(points), "points", len(faces), "faces", len(BONES), "joints")
