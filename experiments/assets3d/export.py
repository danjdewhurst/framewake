"""Run with the pinned bpy wheel. All source geometry and pixels are synthetic."""
import math
from pathlib import Path
import struct
import sys
import zlib

import bpy

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
assert bpy.app.version == (4, 5, 3)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.render.threads_mode = "FIXED"
scene.render.threads = 2


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def pixel(x, y):
    if x < 5 and y < 5:
        return bytes.fromhex("b09cfa")
    if x >= 27 and y >= 27:
        return bytes.fromhex("ec6351")
    if x in (1, 30) or y in (1, 30):
        return bytes.fromhex("87e8dc")
    return bytes.fromhex("28536d" if (x//4 + y//4) % 2 else "366780")


png = out / "grid.png"
rows = [b"\0" + b"".join(pixel(x, y) for x in range(32)) for y in range(32)]
png.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 32, 32, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def material(name, rgb, texture=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    tree = mat.node_tree
    base = tree.nodes["Principled BSDF"].inputs["Base Color"]
    base.default_value = (*rgb, 1)
    if texture:
        image = tree.nodes.new("ShaderNodeTexImage")
        image.image = bpy.data.images.load(str(png))
        image.interpolation = "Closest"
        tree.links.new(image.outputs["Color"], base)
    return mat


def place(obj, name, identity, location, scale, parent=None):
    obj.name = name
    obj["fw_id"] = identity
    obj.parent = parent
    obj.location = location
    obj.scale = scale
    return obj


def box(name, identity, location, scale, mat, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    obj.data.materials.append(mat)
    for loop in obj.data.loops:
        x, y, z = obj.data.vertices[loop.vertex_index].co
        normal = loop.normal
        u = y if abs(normal.x) > .5 else x
        v = y if abs(normal.z) > .5 else z
        obj.data.uv_layers.active.data[loop.index].uv = (u + .5, v + .5)
    return place(obj, name, identity, location, scale, parent)


def instance(source, *args):
    copy = source.copy()
    scene.collection.objects.link(copy)
    return place(copy, *args)


grid = material("Sea", (1, 1, 1), True)
yellow = material("Cargo", (1, .51, .045))
ink = material("Index", (.015, .04, .09))
orange = material("Bearing", (1, .085, .025))
box("Deck", 10, (0, 0, -.2), (8, 6, .4), grid)
support = box("Support", 90, (0, 0, -.25), (7.8, 5.8, .5), ink)
support["collision"] = True
bpy.ops.object.empty_add()
pivot = place(bpy.context.object, "Pivot", 20, (0, .6, 0), (1, 1, 1))
pivot.rotation_euler.z = math.pi / 2
left = box("Parcel", 21, (0, 1.65, .75), (1.5, 1.5, 1.5), yellow, pivot)
right = instance(left, "Parcel", 22, (0, -1.65, .75), (1.5, -1.5, 1.5), pivot)
mark = box("I", 31, (-.505, 0, 0), (.015, .095, .55), ink, left)
for index, offset in enumerate((-.105, .105)):
    instance(mark, "II", 32 + index, (-.505, offset, 0), (.015, .095, .55), right)
# A tapered, off-centre pointer. The narrow end points toward Blender +X.
pointer = box("Pointer", 40, (0, -1.45, .23), (2.6, 1, .46), orange)
for vertex in pointer.data.vertices:
    if vertex.co.x > 0:
        vertex.co.y = vertex.co.y * .12 + .24


def export(stem):
    bpy.context.view_layer.update()
    result = bpy.ops.export_scene.gltf(
        filepath=str(out / (stem + ".glb")), export_format="GLB",
        export_yup=True, export_extras=True, export_texcoords=True, export_normals=True,
        export_animations=False, export_skins=False, export_image_format="AUTO",
        export_draco_mesh_compression_enable=False, export_attributes=False)
    assert result == {"FINISHED"}


export("original")
for vertex in pointer.data.vertices:
    if vertex.co.x > 0:
        vertex.co.y -= .56
export("visual")
support.location.z += .25
export("trial")
