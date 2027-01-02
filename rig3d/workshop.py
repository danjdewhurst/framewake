"""What the scripts of both characters share: parts of a body, its skeleton, its clips and the export."""

import json
from math import cos, pi, sin, tau
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Matrix, Vector


def begin(name, number, credit):
    """An empty scene, and the new directory that the command names."""
    if (not bpy.app.background or bpy.data.filepath or "--factory-startup" not in sys.argv or sys.argv[-2] != "--"):
        raise SystemExit("Use blender --background --factory-startup --python SCRIPT.py -- NEW_DIRECTORY")
    out = Path(sys.argv[-1]).resolve()
    out.mkdir()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = name
    scene.render.fps = 60
    scene["fw_project"] = 720
    scene["fw_id"] = number
    scene["fw_source"] = credit
    scene["fw_licence"] = "MIT"
    scene["fw_credit"] = "Framewake contributors"
    return scene, out


def skeleton(scene, name, bones):
    frame = bpy.data.armatures.new("Frame")
    figure = bpy.data.objects.new(name, frame)
    scene.collection.objects.link(figure)
    bpy.context.view_layer.objects.active = figure
    bpy.ops.object.mode_set(mode="EDIT")
    for name, parent, head, tail in bones:
        bone = frame.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        if parent:
            bone.parent = frame.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    return figure


# One mesh. Each part adds rings of points, faces, a material and the joints
# that move each point.
points, faces, paint, pull = [], [], [], []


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


def dress(scene, figure, materials, shapes):
    """The mesh of all parts, with its materials, weights and shapes."""
    mesh = bpy.data.meshes.new("Body")
    mesh.from_pydata([tuple(p) for p in points], [], faces)
    skin = bpy.data.objects.new("Body", mesh)
    scene.collection.objects.link(skin)
    skin.parent = figure
    for key, (name, colour, glow) in enumerate(materials):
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
    groups = {bone.name: skin.vertex_groups.new(name=bone.name) for bone in figure.data.bones}
    for i, weights in enumerate(pull):
        for name, w in weights.items():
            if w > 0:
                groups[name].add([i], w, "REPLACE")
    skin.shape_key_add(name="Basis")
    for name, offsets in shapes:
        shape = skin.shape_key_add(name=name)
        for i, d in offsets.items():
            shape.data[i].co = points[i] + d
    skin.modifiers.new("Frame", "ARMATURE").object = figure
    mesh.update()
    return skin


def turn(x=0, y=0, z=0):
    return Euler((x, y, z)).to_quaternion()


def publish(scene, figure, skin, clips, file, reference_file=None):
    """Key every clip, write down what Blender makes of them, and export."""
    rest = {b.name: b.matrix_local.to_quaternion() for b in figure.data.bones}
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


    for name, last, loop, travel, marks, pose in clips:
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
        for name, *_ in clips:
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
    if reference_file:
        reference_file.write_text(json.dumps({"rest": still, "clips": reference}, separators=(",", ":")) + "\n")
    status = bpy.ops.export_scene.gltf(
        filepath=str(file), export_format="GLB", export_yup=True, export_extras=True, export_normals=True,
        export_texcoords=False, export_tangents=False, export_materials="EXPORT", export_cameras=False, export_lights=False,
        export_skins=True, export_influence_nb=4, export_morph=True, export_morph_normal=True, export_morph_tangent=False,
        export_try_sparse_sk=False, export_animations=True, export_animation_mode="ACTIONS", export_force_sampling=True,
        export_optimize_animation_size=True, export_anim_single_armature=True, export_reset_pose_bones=True)
    assert status == {"FINISHED"}
    print(f"{scene.name} export:", len(points), "points", len(faces), "faces", len(figure.data.bones), "joints")
