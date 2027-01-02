"""Turn an FBX file into a GLB for the scenery or rig importer, in an empty Blender process.

blender --background --factory-startup --python-exit-code 1 --python convert.py -- SOURCE.fbx FACTS.json OUT.glb

FACTS.json says what an FBX file cannot say. The numbers of things without an `fw_id` go into
IDS, beside the facts, and never change. Keep both files with the source. See README.md.
"""

import json
import os
from pathlib import Path
import re
import sys
import tempfile

import bpy

TICKS = 60
MOST = 2**31 - 1


def stop(reason):
    raise SystemExit(f"convert: {reason}")


if not bpy.app.background or "--factory-startup" not in sys.argv or "--" not in sys.argv or len(sys.argv) - sys.argv.index("--") != 4:
    stop("Use blender --background --factory-startup --python-exit-code 1 --python convert.py -- SOURCE.fbx FACTS.json OUT.glb")
source, told, out = (Path(a).resolve() for a in sys.argv[-3:])
book = told.with_suffix(".ids.json")
if source.suffix.lower() != ".fbx" or out.suffix != ".glb" or not out.parent.is_dir() or out.is_dir() or book.is_dir():
    stop("The source has to be an .fbx file, and the output a .glb file in a folder that is there.")
try:
    facts = json.loads(told.read_text(encoding="utf-8"))
    was = book.read_bytes() if book.exists() else None
    ids = {} if was is None else json.loads(was)
except (OSError, ValueError) as error:
    stop(error)
start = json.dumps(ids, sort_keys=True)
if type(ids) is not dict or was is not None and not ids:
    stop(f"{book.name} has no numbers in it. Get the one back that was there.")
odd = facts.keys() - {"project", "id", "source", "licence", "credit", "scale", "clips", "materials"}
if odd or not {"project", "id", "source", "licence", "credit"} <= facts.keys():
    stop(f"The facts need project, id, source, licence and credit. Not known: {sorted(odd)}")

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
try:
    bpy.ops.wm.fbx_import(filepath=str(source), global_scale=facts.get("scale", 1), anim_offset=0)
except RuntimeError as error:
    stop(f"Blender cannot read {source.name}. {error}")
if not any(o.type == "MESH" for o in bpy.data.objects):
    stop(f"There is no mesh in {source.name}.")
skeletons = [o for o in bpy.data.objects if o.type == "ARMATURE"]
dropped = []
for thing in [o for o in bpy.data.objects if o.type in {"CAMERA", "LIGHT"}]:
    if thing.children:
        stop(f"{thing.name} is a {thing.type.lower()} with things on it. Put them on an empty object.")
    dropped.append(f"{thing.type.lower()} {thing.name}")
    bpy.data.objects.remove(thing)


def users(mesh):
    return sorted(o.name for o in bpy.data.objects if o.data == mesh)


def number(kind, things, users=None):
    """Give each thing its number: its own `fw_id`, the one that the book has for it, or a new one.

    The book keeps each number for good: by the name of the thing, in `given` if the source gave
    it, and in `gone` if no name has it any more. So no number goes to another thing later, and a
    thing that loses its `fw_id` in an export keeps its number by its name.

    Some programs give all meshes one name, and Blender adds an end to all but one of them. Which
    one is which can change with each file. Such a name is in `shared` from then on, and the
    objects that have the mesh say which one it is. The book has these in `of`.
    """
    page = ids.setdefault(kind, {})
    known, of = page.setdefault("names", {}), page.setdefault("of", {})
    given, gone, shared = (page.setdefault(k, []) for k in ("given", "gone", "shared"))
    names, base = {t.name for t in things}, lambda name: re.sub(r"\.\d{3}$", "", name)
    for name in sorted({base(t.name) for t in things if base(t.name) != t.name and base(t.name) in names and (users or "fw_id" not in t)}):
        if not users:
            stop(f"Two {kind} have the name {name}. Give each its own name in the source.")
        if name not in shared:
            shared.append(name)
            for old in [n for n in known if base(n) == name]:
                gone.append(known.pop(old))

    def before(mesh):
        """The number that the objects of a mesh had for theirs, if the name does not say it."""
        had = {of[o] for o in users(mesh) if o in of}
        if len(had) > 1:
            stop(f"{' and '.join(users(mesh))} have one mesh now, and had others before. Give each of the {kind} its own name in the source.")
        return had
    for thing in sorted((t for t in things if "fw_id" in t), key=lambda t: t.name):
        mine, name = thing["fw_id"], thing.name
        if type(mine) is not int or not 1 <= mine <= MOST:
            stop(f"{name} has the fw_id {mine}. It has to be a whole number from 1 to {MOST}.")
        if base(name) in shared:
            had = before(thing)
            if mine not in given and had and had != {mine}:
                stop(f"{name} of {' and '.join(users(thing))} has the fw_id {mine}, and {book.name} says something else. Change one of them.")
        elif known.get(name, mine) != mine:
            stop(f"{name} of the {kind} has the fw_id {mine}, and {book.name} has {known[name]} for it. Change one of them.")
        if mine in gone and mine not in given:
            stop(f"{name} of the {kind} has the fw_id {mine}, and {book.name} had that for another one. Give it another one.")
        if mine not in given and known.get(name) != mine and mine in of.values() and mine not in {of.get(o) for o in users(thing)}:
            stop(f"{name} of the {kind} has the fw_id {mine}, and {book.name} has that for a mesh of {' and '.join(sorted(o for o in of if of[o] == mine))}. Give it another one.")
        for old in [n for n, value in known.items() if value == mine and n != name]:
            # A thing with its own number can get another name. A number of the book has only the name.
            if mine not in given or old in names:
                stop(f"{name} of the {kind} has the fw_id {mine}, and {book.name} has that for {old}. Give it another one.")
            del known[old]
        if base(name) not in shared:
            known[name] = mine
        if mine not in given:
            given.append(mine)
    top = max([0, *known.values(), *of.values(), *given, *gone])
    for thing in sorted((t for t in things if "fw_id" not in t), key=lambda t: (users(t) if users else [], t.name)):
        name = thing.name
        if base(name) in shared:
            found = before(thing)
            mine = found.pop() if found else None
        else:
            mine = known.get(name)
        if mine is None:
            mine = top = top + 1
            if top > MOST:
                stop(f"There is no number after {MOST} for {name}. Give it an fw_id in the source.")
        if base(name) not in shared:
            known[name] = mine
        thing["fw_id"] = mine
    seen = {}
    for thing in things:
        if seen.setdefault(thing["fw_id"], thing.name) != thing.name:
            stop(f"{seen[thing['fw_id']]} and {thing.name} of the {kind} have the same number. Give each its own fw_id in the source.")
        for o in users(thing) if users else []:
            if of.get(o, thing["fw_id"]) != thing["fw_id"]:
                gone.append(of[o])
            of[o] = thing["fw_id"]
    gone[:] = set(gone) - {*known.values(), *of.values()}
    for numbers in (given, gone, shared):
        numbers[:] = sorted(set(numbers))


number("materials", [m for m in bpy.data.materials if m.users])
if not skeletons:
    number("objects", list(bpy.data.objects))
    number("meshes", [m for m in bpy.data.meshes if m.users], users)

pictures = {}


def plain(image):
    """Is this a PNG with red, green and blue in 8 bits each, and no lines out of order?

    The scenery importer reads nothing else. An FBX file often has JPEG.
    """
    data = image.packed_file.data if image.packed_file else Path(bpy.path.abspath(image.filepath)).read_bytes()
    return data[:8] == b"\x89PNG\r\n\x1a\n" and data[24] == 8 and data[25] in (2, 6) and data[28] == 0 and b"tRNS" not in data


def png(image):
    """The same picture as such a PNG, in this process only."""
    if image.name not in pictures:
        new = bpy.data.images.new(image.name, *image.size, alpha=image.channels == 4)
        new.colorspace_settings.name = image.colorspace_settings.name
        new.pixels[:] = image.pixels[:]
        new.file_format = "PNG"
        new.pack()
        pictures[image.name] = new
    return pictures[image.name]


wanted = facts.get("materials", {})
for name, told_of in wanted.items():
    if name not in bpy.data.materials:
        stop(f"The facts name the material {name}, and it is not in {source.name}.")
    if told_of.keys() - {"opaque", "rough", "metal", "map"}:
        stop(f"The material {name} can have opaque, rough, metal and map in the facts.")
for paint in bpy.data.materials:
    told_of, tree = wanted.get(paint.name, {}), paint.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    for node in tree.nodes:
        if node.type == "TEX_IMAGE" and (not node.image or not node.image.has_data and not node.image.packed_file and not Path(bpy.path.abspath(node.image.filepath)).is_file()):
            stop(f"{paint.name} needs the picture {node.image.filepath if node.image else ''}, and it is not there.")
    alpha = shader.inputs["Alpha"]
    clear = alpha.default_value
    if alpha.is_linked:
        picture = alpha.links[0].from_node.image
        clear = min(picture.pixels[:][3::4]) if picture.channels == 4 else 1
        tree.links.remove(alpha.links[0])
    if clear < 1 and not told_of.get("opaque"):
        stop(f"{paint.name} lets light through, and the importers take no such material. Say opaque in the facts to fill it.")
    alpha.default_value = 1
    # FBX keeps the light model of the nineties. These values come from it and mean nothing here.
    for label, value in (("Specular IOR Level", .5), ("IOR", 1.5), ("Coat Weight", 0), ("Sheen Weight", 0)):
        shader.inputs[label].default_value = value
    shader.inputs["Specular Tint"].default_value = (1, 1, 1, 1)
    for fact, label in (("rough", "Roughness"), ("metal", "Metallic")):
        if fact in told_of:
            for link in list(shader.inputs[label].links):
                tree.links.remove(link)
            shader.inputs[label].default_value = told_of[fact]
    if "map" in told_of:
        # Red is the shade in corners, green is rough and blue is metal, as glTF has it.
        try:
            image = bpy.data.images.load(str(told.parent / told_of["map"]))
        except RuntimeError as error:
            stop(error)
        image.colorspace_settings.name = "Non-Color"
        picture, split = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeSeparateColor")
        picture.image = image
        tree.links.new(picture.outputs["Color"], split.inputs["Color"])
        for channel, label in (("Green", "Roughness"), ("Blue", "Metallic")):
            tree.links.new(split.outputs[channel], shader.inputs[label])
    for node in [n for n in tree.nodes if n.type == "TEX_IMAGE" and any(o.is_linked for o in n.outputs)]:
        if skeletons:
            stop(f"{paint.name} has the picture {node.image.name}, and the rig importer takes plain colours only. Take it out of the source.")
        if not plain(node.image):
            node.image = png(node.image)

actions = list(bpy.data.actions)
if actions and not skeletons:
    stop("The file moves things without a skeleton. Neither importer takes that. Leave the clips out of the export.")
clips = facts.get("clips", {})
short = [a.name.rsplit("|", 1)[-1] for a in actions]
if sorted(short) != sorted(clips):
    stop(f"The file has the clips {sorted(short)}, and the facts have {sorted(clips)}. Each needs its own name.")
rate = scene.render.fps / scene.render.fps_base
scene.render.fps, scene.render.fps_base = TICKS, 1
for action, name in zip(actions, short):
    action.name = name
    odd = clips[name].keys() - {"loop", "travel", "marks"}
    if odd:
        stop(f"The clip {name} has facts that are not known: {sorted(odd)}")
    # The file has its own frames. Here one frame is one tick, and a clip begins at zero.
    first, grow = action.frame_range[0], TICKS / rate
    for bag in [b for layer in action.layers for strip in layer.strips for b in strip.channelbags]:
        for curve in list(bag.fcurves):
            values = [key.co.y for key in curve.keyframe_points]
            if curve.data_path in {"location", "rotation_euler", "rotation_quaternion", "scale"}:
                # Blender writes these for the object that holds the skeleton, and they stand still.
                if max(values) - min(values) > 1e-5:
                    stop(f"The clip {name} moves the object that holds the skeleton. Move the root joint instead.")
                bag.fcurves.remove(curve)
                continue
            for key in curve.keyframe_points:
                for side in (key.handle_left, key.co, key.handle_right):
                    side.x = (side.x - first) * grow
    action["fw_loop"], action["fw_travel"] = bool(clips[name].get("loop")), bool(clips[name].get("travel"))
    marks = [n for pair in clips[name].get("marks", []) for n in pair]
    if marks:
        action["fw_marks"] = marks
for thing in [o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys]:
    names = thing.data.shape_keys.key_blocks.keys()
    for name in names:
        # Assimp cuts a face at each material, and then it moves the wrong corners.
        if re.search(r"\.\d{3}$", name) and name[:-4] in names:
            stop(f"{thing.name} has two face shapes with the name {name[:-4]}. Give each its own name in the source.")
# The importer wants the skeleton at zero, without a turn. So the turn goes into the joints.
for thing in skeletons:
    size = thing.matrix_world.to_scale()
    if max(size) - min(size) > 1e-5 or min(size) <= 0:
        stop(f"The object {thing.name} that holds the skeleton has three sizes. Apply its size in the source.")
    for action in actions:
        for curve in [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]:
            if curve.data_path.endswith("].location"):
                for key in curve.keyframe_points:
                    for side in (key.handle_left, key.co, key.handle_right):
                        side.y *= size[0]
    bpy.ops.object.select_all(action="DESELECT")
    for one in [thing, *thing.children]:
        one.select_set(True)
    bpy.context.view_layer.objects.active = thing
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # Blender joins a bone to one that ends where it begins, and then it cannot move by itself.
    bpy.ops.object.mode_set(mode="EDIT")
    for bone in thing.data.edit_bones:
        bone.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
# The pose of the file is the one at rest, and not a tick of a clip. Each clip is one track.
faces = [m.shape_keys for m in bpy.data.meshes if m.shape_keys]
for thing in skeletons:
    for bone in thing.pose.bones:
        bone.matrix_basis.identity()
for face in faces:
    for key in face.key_blocks:
        key.value = 0
for thing in [*skeletons, *faces] if actions else []:
    thing.animation_data_clear()
    data = thing.animation_data_create()
    for action in actions:
        slot = next((x for x in action.slots if x.target_id_type == thing.id_type), None)
        if slot:
            track = data.nla_tracks.new()
            track.name = action.name
            track.strips.new(action.name, 0, action).action_slot = slot

for key in ("project", "id", "source", "licence", "credit"):
    scene[f"fw_{key}"] = facts[key]
corners = [o.matrix_world @ v.co for o in bpy.data.objects if o.type == "MESH" for v in o.data.vertices]
if not corners:
    stop(f"The meshes of {source.name} have no corners.")
report = {
    "metres": [round(max(c[k] for c in corners) - min(c[k] for c in corners), 3) for k in (0, 2, 1)],
    "objects": len(bpy.data.objects), "meshes": len([m for m in bpy.data.meshes if m.users]),
    "materials": len(bpy.data.materials), "clips": {a.name: round(a.frame_range[1]) for a in actions}, "left_out": dropped}
# Write both files beside their places, under names that nobody has. Then the two changes are short.
with tempfile.TemporaryDirectory(prefix=".convert-", dir=out.parent) as new, tempfile.TemporaryDirectory(prefix=".convert-", dir=book.parent) as page:
    made, words = Path(new) / out.name, json.dumps(ids, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    bpy.ops.export_scene.gltf(
        filepath=str(made), export_format="GLB", export_yup=True, export_extras=True, export_normals=True,
        export_texcoords=not skeletons, export_tangents=not skeletons, export_cameras=False, export_lights=False,
        export_influence_nb=4, export_morph_normal=True, export_try_sparse_sk=False, export_animations=bool(actions),
        export_animation_mode="ACTIONS", export_force_sampling=True, export_anim_single_armature=True, export_reset_pose_bones=True)
    if not made.is_file():
        stop("Blender wrote no GLB.")
    new_book, old_book = Path(page) / "new", Path(page) / "old"
    new_book.write_text(words, encoding="utf-8")
    if was is not None:
        old_book.write_bytes(was)
    # The book goes first. If this stops between the two, it has numbers that nothing uses yet. To
    # go back needs no room on the disk, because both versions are there.
    changed = start != json.dumps(ids, sort_keys=True)
    if changed:
        os.replace(new_book, book)
    try:
        os.replace(made, out)
    except OSError as error:
        if changed and was is None:
            book.unlink()
        elif changed:
            os.replace(old_book, book)
        stop(f"{out.name} cannot be written, so the numbers are as they were. {error}")
print("convert:", json.dumps(report))
