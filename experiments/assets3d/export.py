"""Run with the pinned bpy wheel. All source geometry and pixels are synthetic."""
import math
from pathlib import Path
import struct
import sys
import zlib

import bpy

if (__name__ != "__main__" or len(sys.argv) != 2 or not bpy.app.background or
        bpy.app.binary_path or bpy.data.filepath or bpy.app.version != (5, 2, 6)):
    raise SystemExit("Use a fresh Python process with bpy 5.2.6 and one fixture output directory")

out = Path(sys.argv[1]).resolve()
out.mkdir()


def empty_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    return scene


scene = empty_scene()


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


def export(stem, texcoords=True):
    bpy.context.view_layer.update()
    result = bpy.ops.export_scene.gltf(
        filepath=str(out / (stem + ".glb")), export_format="GLB",
        export_yup=True, export_extras=True, export_texcoords=texcoords, export_normals=True,
        export_animations=False, export_skins=False, export_image_format="AUTO",
        export_draco_mesh_compression_enable=False, export_attributes=False)
    if result != {"FINISHED"}:
        raise RuntimeError(f"Failed to export {stem}")


export("original")
for vertex in pointer.data.vertices:
    if vertex.co.x > 0:
        vertex.co.y -= .56
export("visual")
support.location.z += .25
export("trial")

# A separate untextured scene. The six-sided tower tapers continuously.
scene = empty_scene()
navy = material("Steel", (.035, .09, .15))
teal = material("Quay", (.065, .29, .32))
foam = material("Porcelain", (.94, .88, .67))
red = material("Signal", (.93, .078, .034))
gold = material("Beacon", (1, .72, .075))
aqua = material("Marker", (.18, .88, .74))

box("Foundation", 101, (0, 0, -.37), (7, 5, .38), navy)
box("Quay", 102, (0, 0, -.09), (7, 5, .18), teal)
box("Support", 190, (0, 0, -.28), (7, 5, .56), navy)["collision"] = True


def ring(name, identity, z, height, lower, upper, mat):
    bpy.ops.mesh.primitive_cone_add(vertices=6, depth=height, radius1=lower, radius2=upper,
                                    calc_uvs=False)
    obj = bpy.context.object
    obj.data.materials.append(mat)
    return place(obj, name, identity, (-1.45, .15, z + height/2), (1, 1, 1))


ring("Plinth", 110, 0, .26, 1.23, 1.12, navy)
ring("Base", 111, .26, .74, 1, .88, foam)
ring("Band", 112, 1, .74, .88, .76, red)
ring("Chamber", 113, 1.74, .74, .76, .64, foam)
ring("Gallery", 114, 2.48, .19, .92, .92, navy)
ring("Light", 115, 2.67, .78, .52, .52, gold)
ring("Roof", 116, 3.45, .66, .74, 0, red)
stripe = box("Guide", 120, (1.6, -1.73, .014), (2.68, .08, .028), aqua)
instance(stripe, "Guide", 121, (1.6, 1.73, .014), (2.68, .08, .028))
# Two chevrons point toward the tip of the quay.
for index, x in enumerate((1, 1.96)):
    for j, sign in enumerate((-1, 1)):
        plank = instance(stripe, "Arrow", 122 + 2*index + j, (x, sign*.38, .02), (1, .23, .04))
        plank.rotation_euler.z = -sign*math.pi/3
bollard = box("Bollard", 130, (3.15, -2.15, .28), (.36, .36, .56), gold)
instance(bollard, "Bollard", 131, (3.15, 2.15, .28), (.36, .36, .56))
export("beacon", texcoords=False)
