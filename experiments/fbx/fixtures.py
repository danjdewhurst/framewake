"""Write FBX files for the comparison from our own two MIT models, in an empty Blender process.

blender --background --factory-startup --python-exit-code 1 --python fixtures.py -- NEW_DIRECTORY
"""

from pathlib import Path
import sys
import types

import bpy
from bpy_extras.io_utils import axis_conversion
from io_scene_fbx import export_fbx_bin

if not bpy.app.background or "--factory-startup" not in sys.argv or sys.argv[-2] != "--":
    raise SystemExit("Use blender --background --factory-startup --python fixtures.py -- NEW_DIRECTORY")
out = Path(sys.argv[-1]).resolve()
out.mkdir()
root = Path(__file__).resolve().parents[2]
SOURCES = {"glasshouse": root / "scenery3d/glasshouse.glb", "lamplighter": root / "rig3d/lamplighter.glb"}
# The axes and units that other programs write. The file says centimetres and each object is a
# hundred times larger, or the file says metres. In the last one the file says centimetres, and
# the points and places are in centimetres too.
KINDS = {
    "y-up-objects": ("Y", "-Z", "FBX_SCALE_NONE"),
    "y-up-metres": ("Y", "-Z", "FBX_SCALE_ALL"),
    "z-up-metres": ("Z", "Y", "FBX_SCALE_UNITS"),
    "z-up-side": ("Z", "-X", "FBX_SCALE_ALL"),
    "y-up-points": ("Y", "-Z", "FBX_SCALE_ALL"),
}


def start(name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 60
    bpy.ops.import_scene.gltf(filepath=str(SOURCES[name]))
    # The glTF import adds a shape for its bones, and an empty above a skinned mesh.
    for thing in [o for o in bpy.data.objects if o.name == "Icosphere" or (o.type == "EMPTY" and name == "lamplighter")]:
        bpy.data.objects.remove(thing)
    for mesh in [o for o in bpy.data.objects if o.type == "MESH" and name == "lamplighter"]:
        mesh.name = mesh.data.name


@bpy.app.handlers.persistent
def face_follows(scene, *_):
    """Blender's export changes the clip of the skeleton only. Without this each clip has the face of the first."""
    body, face = bpy.data.objects.get("Lamplighter"), bpy.data.meshes.get("Body")
    if body and body.animation_data and face and face.shape_keys.animation_data.action != body.animation_data.action:
        face.shape_keys.animation_data.action = body.animation_data.action


bpy.app.handlers.frame_change_pre.append(face_follows)


def write(name, kind, props=True):
    up, front, unit = KINDS[kind]
    teller = types.SimpleNamespace(report=lambda level, text: print("fbx:", level, text))
    # The operator has the same settings. Its animation half needs an older Python than Ubuntu has.
    done = export_fbx_bin.save(
        teller, bpy.context, filepath=str(out / name), axis_up=up, axis_forward=front,
        global_matrix=axis_conversion(to_forward=front, to_up=up).to_4x4(), apply_unit_scale=True,
        apply_scale_options=unit, global_scale=.01 if kind == "y-up-points" else 1, use_custom_props=props, path_mode="COPY", embed_textures=True,
        use_metadata=False, use_tspace=False, bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0)
    if done != {"FINISHED"}:
        raise SystemExit(f"Blender did not write {name}.")


for name in SOURCES:
    start(name)
    for kind in [k for k in KINDS if k != "y-up-points"]:
        write(f"{name}-{kind}.fbx", kind)
    # Most files have names only.
    write(f"{name}-names.fbx", "y-up-objects", props=False)

# Blender has metres, so the scene gets a hundred times larger and the file says that it is not.
start("glasshouse")
for mesh in bpy.data.meshes:
    for v in mesh.vertices:
        v.co *= 100
for thing in bpy.data.objects:
    thing.location *= 100
write("glasshouse-y-up-points.fbx", "y-up-points")

# A later version of the same scene, from an artist who gives no numbers. One thing is new, one
# is gone, one has another place, and the order in the file is another one.
start("glasshouse")
new = bpy.data.objects.new("Annex", bpy.data.meshes["Collar"])
bpy.context.scene.collection.objects.link(new)
gone, moved = bpy.data.objects["Piece 1"], bpy.data.objects["Piece 2"]
bpy.data.objects.remove(gone)
moved.location.x += 1
write("glasshouse-changed.fbx", "y-up-objects", props=False)



def small(name, things, picture=None):
    """A few boxes, each with an fw_id or without one, and a picture on them."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    paint = bpy.data.materials.new("Paint")
    paint["fw_id"] = 1
    paint.use_nodes = True
    if picture:
        node = paint.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = picture()
        paint.node_tree.links.new(node.outputs["Color"], paint.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    for i, (thing, number) in enumerate(things.items()):
        bpy.ops.mesh.primitive_cube_add(location=(3 * i, 0, 0))
        cube = bpy.context.object
        cube.name = cube.data.name = thing
        cube.data.materials.append(paint)
        if number:
            cube["fw_id"] = cube.data["fw_id"] = number
    write(name, "y-up-objects")


def jpeg():
    image = bpy.data.images.new("Rust", 8, 8)
    image.pixels[:] = [x for k in range(64) for x in ((k % 8) / 7, k // 8 / 7, .2, 1)]
    image.filepath_raw, image.file_format = str(out / "rust.jpg"), "JPEG"
    image.save()
    return bpy.data.images.load(image.filepath_raw)


small("ids-given.fbx", {"One": 1, "Other": None})
small("ids-gone.fbx", {"Other": None, "Two": None})
small("ids-renamed.fbx", {"Uno": 1, "Other": None})
small("ids-silent.fbx", {"Uno": None, "Other": None})
small("ids-taken.fbx", {"Late": 2})
small("ids-changed.fbx", {"Other": 9})
small("jpeg.fbx", {"Sign": None}, jpeg)
start("lamplighter")
coat = bpy.data.materials["Coat"]
node = coat.node_tree.nodes.new("ShaderNodeTexImage")
node.image = jpeg()
coat.node_tree.links.new(node.outputs["Color"], coat.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
write("lamplighter-picture.fbx", "y-up-objects")

# What neither importer takes: a pane that lets light through, with a camera and a lamp beside
# it, and a thing that moves without a skeleton.
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add()
cube = bpy.context.object
cube.name = cube.data.name = "Pane"
paint = bpy.data.materials.new("Glass")
paint.use_nodes = True
paint.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = .5
cube.data.materials.append(paint)
bpy.ops.object.camera_add()
bpy.ops.object.light_add()
write("pane.fbx", "y-up-objects")
cube.keyframe_insert("location", frame=0)
cube.location.x = 2
cube.keyframe_insert("location", frame=60)
paint.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 1
write("swing.fbx", "y-up-objects")

# Clips at 30 frames in a second that begin at frame 1, as many programs write them.
start("lamplighter")
bpy.context.scene.render.fps = 30
for action in bpy.data.actions:
    for curve in [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]:
        for key in curve.keyframe_points:
            for side in (key.handle_left, key.co, key.handle_right):
                side.x = 1 + side.x / 2
write("lamplighter-late.fbx", "y-up-metres")
