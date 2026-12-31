"""Write a synthetic Blender greenhouse and a world-space reference into a new directory."""

import json
from math import cos, pi, sin, tan
from pathlib import Path
import struct
import sys
import zlib

import bmesh
import bpy
from mathutils import Matrix

if (__name__ != "__main__" or not bpy.app.background or bpy.data.filepath or
        "--factory-startup" not in sys.argv or sys.argv[-2] != "--"):
    raise SystemExit("Use blender --background --factory-startup --python author.py -- NEW_DIRECTORY")
out = Path(sys.argv[-1]).resolve()
out.mkdir()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = "Glasshouse"
scene["fw_project"] = 720
scene["fw_id"] = 9000
scene["fw_source"] = "Glasshouse · original meshes and textures"
scene["fw_licence"] = "MIT"
scene["fw_credit"] = "Framewake contributors"


def chunk(tag, raw):
    return struct.pack(">I", len(raw)) + tag + raw + struct.pack(">I", zlib.crc32(tag + raw))


def texture(label, pixel, linear):
    size = 64
    raw = b"".join(b"\0" + b"".join(bytes((*pixel(x, y), 255)) for x in range(size)) for y in range(size))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    path = out / (label + ".png")
    path.write_bytes(png + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    image = bpy.data.images.load(str(path))
    image.colorspace_settings.name = "Non-Color" if linear else "sRGB"
    return image


def tile(x, y):
    if x % 16 == 0 or y % 16 == 0:
        return (22, 51, 61)
    return (52, 98, 102) if (x // 16 + y // 16) % 2 else (65, 126, 125)


def material(name, key, colour, metal=0, rough=.6):
    mat = bpy.data.materials.new(name)
    mat["fw_id"] = key
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = rough
    return mat


def connect(mat, image, socket):
    tree = mat.node_tree
    textures = tree.nodes.new("ShaderNodeTexImage")
    textures.image = image
    target = tree.nodes.get("Principled BSDF").inputs[socket]
    if socket == "Normal":
        normal = tree.nodes.new("ShaderNodeNormalMap")
        tree.links.new(textures.outputs["Color"], normal.inputs["Color"])
        tree.links.new(normal.outputs["Normal"], target)
    elif socket == "Roughness":
        separate = tree.nodes.new("ShaderNodeSeparateColor")
        tree.links.new(textures.outputs["Color"], separate.inputs["Color"])
        tree.links.new(separate.outputs["Green"], target)
        tree.links.new(separate.outputs["Blue"], tree.nodes.get("Principled BSDF").inputs["Metallic"])
    else:
        tree.links.new(textures.outputs["Color"], target)


floor = material("Enamel", 101, (1, 1, 1), 1, 1)
connect(floor, texture("Tiles", tile, False), "Base Color")
connect(floor, texture("Glaze", lambda x, y: (255, 64 + y * 2, x * 2), True), "Roughness")
connect(floor, texture("Grout", lambda x, y: (128 + 20 * (x % 16 == 0), 128, 254), True), "Normal")
steel = material("Structure", 102, (.032, .085, .12), .73, .29)
brass = material("Brass", 103, (.92, .44, .08), .7, .27)
pot = material("Terracotta", 104, (.68, .14, .052))
leaf = material("Rosette", 105, (.08, .44, .20))
light = material("Glow", 106, (.87, .68, .2))
light.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1
connect(light, texture("Luminous", lambda x, y: (251, 142 + y, 31 + x), False), "Emission Color")


def shape(key, name, mat, kind="cube"):
    if kind == "round":
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=.5, depth=1)
    else:
        bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    mesh = obj.data
    mesh.name = name
    mesh["fw_id"] = key
    mesh.materials.append(mat)
    if kind == "round":
        bm = bmesh.new()
        bm.from_mesh(mesh)
        # Give the cylinder caps explicit triangles for tangent export.
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        ordered = sorted(bm.faces, key=lambda face: sorted(tuple(v.co) for v in face.verts))
        ranks = {f: i for i, f in enumerate(ordered)}
        bm.faces.sort(key=ranks.__getitem__)
        bm.to_mesh(mesh)
        bm.free()
    bpy.data.objects.remove(obj, do_unlink=True)
    return mesh


def rosette():
    """Five whorls of leaves with a raised midrib. The UV origin is at the root."""
    vertices, uv, faces = [], [], []
    for layer in range(5):
        up = layer / 4
        for blade in range(8):
            theta = pi * blade / 4 + layer * 2.4
            offset = len(vertices)
            for row in range(7):
                t = row / 6
                w = .008 + (.112 - .049 * up) * sin(t * pi) ** .7
                az = theta + .29 * t
                r = .03 + (.54 - .39 * up + .018 * sin(blade)) * t ** 1.6
                z = .022 + t * (.32 + .5 * up) + (.28 - .19 * up) * sin(pi * t)
                for col in (-1, 0, 1):
                    vertices.append((r*cos(az)-w*col*sin(az), r*sin(az)+w*col*cos(az),
                                     z + (.50 if col == 0 else 0) * w))
                    uv.append(((col + 1) * .5, t))
                if row:
                    for col in range(2):
                        j = offset + (row - 1) * 3 + col
                        faces.append((j, j + 3, j + 4, j + 1))
    mesh = bpy.data.meshes.new("Leaves")
    mesh.from_pydata(vertices, [], faces)
    mesh["fw_id"] = 305
    mesh.materials.append(leaf)
    layer = mesh.uv_layers.new()
    for loop in mesh.loops:
        layer.data[loop.index].uv = uv[loop.vertex_index]
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.update()
    return mesh


slab = shape(301, "Floor", floor)
bar = shape(302, "Pillar", steel)
rim = shape(303, "Collar", brass, "round")
planter = shape(304, "Planter", pot, "round")
crown = rosette()
lantern = shape(306, "Lantern", light)


def instance(key, parent, mesh, position, scale=(1, 1, 1), angles=(0, 0, 0)):
    item = bpy.data.objects.new(f"Piece {key}", mesh)
    item["fw_id"] = key
    scene.collection.objects.link(item)
    item.parent = parent
    item.location = position
    item.rotation_euler = angles
    item.scale = scale
    return item


root = instance(1, None, None, (0, 0, 0))
instance(2, root, slab, (0, 0, -.15), (12, 32, .3))
for i in range(8):
    k = 1000 + 100 * i
    bay = instance(k, root, None, (0, -14 + 4 * i, 0))
    instance(k + 88, bay, bar, (0, 0, 7.25), (.22, 4, .22))
    for j, side in enumerate((-1, 1)):
        base = k + 1 + 40 * j
        wall = instance(base, bay, None, (5.5 * side, 0, 0), angles=(0, 0, pi if side == 1 else 0))
        instance(base + 1, wall, bar, (0, 0, 2.5), (.22, .22, 5))
        instance(base + 2, wall, bar, (2.75, 0, 6.125), (6, .23, .22), angles=(0, -.39, 0))
        instance(base + 3, wall, bar, (0, 0, 4.8), (.22, 4, .22))
        instance(base + 4, wall, lantern, (2.75, 0, 5.65), (2.1, .25, .17))
        for mount, x in enumerate((2.05, 3.45)):
            drop = 6.125 + (x - 2.75) * tan(.39) - 5.65
            instance(base + 13 + mount, wall, bar, (x, 0, 5.65 + drop / 2), (.043, .043, drop))
        for q, y in enumerate((-1, 1)):
            b = base + 5 + 4 * q
            plant = instance(b, wall, None, (2.5, y, 0), angles=(0, 0, .21 * i))
            instance(b + 1, plant, planter, (0, 0, .55), (1.25, 1.25, 1.1))
            instance(b + 2, plant, rim, (0, 0, 1.04), (1.38, 1.38, .17))
            instance(b + 3, plant, crown, (0, 0, .97), (2.1, 1.85, 2.45 + .44 * sin(i + y)))
bpy.context.view_layer.update()
coordinates = []
reference = {}
# Blender is Z-up. Store the same world transform in the export's Y-up basis.
basis = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
for obj in scene.objects:
    m = basis @ obj.matrix_world @ basis.transposed()
    reference[obj["fw_id"]] = {
        "parent": obj.parent["fw_id"] if obj.parent else 0,
        "mesh": obj.data["fw_id"] if obj.data else 0,
        "columns": [m[row][col] for col in range(4) for row in range(3)],
    }
    if obj.data:
        for vertex in obj.data.vertices:
            v = obj.matrix_world @ vertex.co
            coordinates.append((v.x, v.z, -v.y))
bounds = [[fn(column) for column in zip(*coordinates)] for fn in (min, max)]
(out / "blender.json").write_text(json.dumps(dict(objects=reference, bounds=bounds), sort_keys=True) + "\n")
status = bpy.ops.export_scene.gltf(filepath=str(out / "glasshouse.glb"), export_format="GLB",
                                   export_yup=True, export_extras=True, export_tangents=True,
                                   export_normals=True, export_texcoords=True, export_materials="EXPORT",
                                   export_cameras=False, export_animations=False)
assert status == {"FINISHED"}
print("Glasshouse export:", len(reference), "nodes", bounds)
