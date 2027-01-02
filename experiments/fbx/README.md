# Bring in an FBX file

**Use Blender to turn an FBX file into a GLB, and give that to the importers that are here.**
[`convert.py`](convert.py) does it offline with one command. Framewake has no FBX importer of its
own, and [it should not get one now](#decision).

This experiment took two models through FBX in both ways and measured what came back: a static
scene and an animated character, from two programs that write FBX.

## Convert a file

You need Blender 5.0. A game that you ship needs nothing of this.

1. Put the `.fbx` file, its pictures and a file with the facts into one folder of your project.
   FBX has no place for these facts, so nobody can read them from it:

   ```json
   {
     "project": 720, "id": 9100,
     "source": "Lamplighter · original mesh, rig and clips", "licence": "MIT", "credit": "Framewake contributors",
     "clips": {
       "hop": {"travel": true, "marks": [[12, 4], [36, 5]]},
       "walk": {"loop": true, "travel": true, "marks": [[0, 1], [18, 2]]}
     }
   }
   ```

2. Convert it, and look at the size in metres that it prints:

   ```sh
   blender --background --factory-startup --python-exit-code 1 \
     --python experiments/fbx/convert.py -- hero.fbx hero.json hero.glb
   ```

3. Give `hero.glb` to the [scenery importer](../../scenery3d/README.md) or to the
   [rig importer](../../rig3d/README.md), which check it as any other GLB.

Commit `hero.fbx`, `hero.json` and `hero.ids.json`. The last one has the number of each thing by
its name, and says which numbers came from an `fw_id` in the source. A later version of the source
keeps these numbers, a new thing gets a new one, and the number of a thing that is gone is not used
again. If a name changes, change it in that file too. A thing with its own `fw_id` needs no such
change. Two things that want one number stop the conversion. A file that does not convert leaves
the old `.glb` and the old numbers as they were.

Some programs give many meshes one name. Then the objects that have the mesh say which one it is.
So keep the names of those objects, or give each mesh its own name. If two objects had a mesh each
and now have one together, the conversion stops.

What the importers ask of a GLB, they ask of your FBX file too:

- **Scenery** has triangles with a texture place, and solid materials. JPEG and other pictures
  become plain PNG with 8 bits on the way, and so does a PNG with a list of colours or with
  lines out of order.
- **A rig** has plain colours. A picture on its materials stops the conversion.

| In the facts | What it does |
| --- | --- |
| `project`, `id`, `source`, `licence`, `credit` | Needed. They go into the pack and into the credits. |
| `scale` | Some programs write another unit than they say. If a person is 2 cm tall, put `100` here. |
| `clips` | One entry for each clip, with `loop`, `travel` and `marks`, as the [rig guide](../../rig3d/README.md#prepare-your-character-in-blender) has them. |
| `materials` | By name: `rough` and `metal` for a program that leaves them out, `map` for a picture with roughness in green and metal in blue, and `opaque` to fill a material that lets light through. |

## What was compared

| | Through Blender | Read directly |
| --- | --- | --- |
| How | `convert.py`, and then our importers | `fbx dump`, a small reader in Blood in this folder |
| Axes and units: Y up and Z up, centimetres and metres, the unit in the size of each object, in the settings or in the points | The same model each time | The same model each time |
| Farthest place of a corner | 0.0025 mm | 0.0035 mm |
| Farthest joint, in each tick of five clips | 0.0012 mm | 0.0056 mm |
| Farthest place of a corner of the skin, in each tenth tick and the last one | 0.0008 mm | 0.0082 mm |
| Sides, of 1 | 0.0008 | 0.0007 |
| Texture places, the material of each triangle, the parent of each joint, and how much each joint holds a corner | The same | The same |
| Colours, glow, metal and roughness as numbers | The same | The same, without a colour that a picture replaces |
| Pictures for colour, sides and glow | The same bytes | The same size, in the same place |
| Picture for roughness and metal | From the facts | Not in the file |
| Clips at 30 frames in a second that start at frame 1. They have each second tick, and that is what was compared. | 60 ticks in a second from tick 0 | The same |
| Face shapes | The same corners, and the same strength in each tick | Names only |
| Names and numbers after a later version | Kept | The numbers in an FBX file change with each export |
| Code to keep | 330 lines of Python for a tool | 610 lines of Blood for a part of the format, and more for each program that writes it |

The original GLB files are the measure. [`compare.py`](compare.py) reads them and the results by
itself and uses no importer. It gives each triangle a partner of its own with the same material and
the same way around, and follows the corners of both through the clips. [`verify.py`](verify.py) first puts mistakes into a good model, such
as one wrong weight or one triangle that is there two times, and each has to be found. Run all of it
with Blood 0.0.25 and Blender 5.0. It takes about two minutes:

```sh
bash .agents/with-scratch.sh python3 -IB experiments/fbx/verify.py
```

If `assimp` is there, it also tries the files of that program. They say centimetres and have
metres in them, have no names for meshes, and split a skin at each material. Roughness, metal and a
glow without a picture get lost. Face shapes end up on the wrong corners, and without their motion.
The converter stops at such a face, so this check takes the character without one. With
`"scale": 100` both ways read the rest.

## What FBX does to a model

- **It is a light model of the nineties.** Blender puts roughness into the shine, and metal into
  the reflection. Other programs do it in other ways or not at all. Look at each material, and
  put the number into the facts if it is wrong.
- **Numbers change.** The number of an object is another one in each export. So a game can only go
  by names, or by an `fw_id` property if the artist gives one. The converter takes both.
- **A clip has no first tick of its own.** It starts at a time. The converter moves it to zero.
- **Bones that touch.** Blender joins a bone to one that ends where it begins. Then it cannot move
  by itself, and its place in the clip gets lost. The converter takes them apart.
- **Each clip with its face.** Blender's FBX export changes only the skeleton from clip to clip,
  so each one gets the face of the first. [`fixtures.py`](fixtures.py) shows how to avoid it.
- **Applied modifiers.** With triangles as an option, Blender writes each object its own mesh. A
  scene with 258 things then has 258 meshes. Leave it off.

## What does not work

A refusal has a reason, and the result names what was left out:

| | Through Blender | Read directly |
| --- | --- | --- |
| A text FBX file | Read | Refused |
| A file from before version 7.1 | Not tried | Refused |
| A material that lets light through | Refused, unless the facts say `opaque` | Read as solid |
| Cameras and lights | Left out and named | Left out and named |
| Motion of things without a skeleton | Refused, because neither importer takes it | Left out and named |
| Steps and curves between two keys | Read | Straight lines, and it says so |
| More than one layer of a clip | Blender decides | The first one, and it says so |
| NURBS and other surfaces, layered textures | Blender decides | Left out and named |
| Left-handed axes | Blender decides | Refused |
| A picture on a character | Refused, because the rig importer takes none | Read |
| A small file that describes a very large model, such as one mesh or one skin in many places | Blender decides | Refused before the work |
| Constraints, control rigs, physics, hair, cloth | Not in an FBX file as something that a game could use. Bake them into joints. | The same |
| More than four joints for one point | The export keeps the four that weigh most | Read |

## Licences

| | |
| --- | --- |
| **Blender** | GPL. It is a tool on the computer of the artist. Nothing of it is in a game or in this repository, and what it writes belongs to you. |
| **ufbx** | MIT. The FBX reader inside Blender. |
| **Assimp** | BSD. Optional, and only in the check. |
| **The SDK of Autodesk** | Closed, with terms of its own. Nothing here uses it. Read those terms before you put it into a tool that you give away. |
| **The format** | Autodesk has no public description of it. The reader here knows what two open programs write, and refuses the rest. |
| **The two models** | Original work of this project, MIT. No FBX file is in the repository. `fixtures.py` writes them. |

A model that you bought can forbid you to give away its source. Then keep the `.fbx` and the
`.glb` out of a public repository. A converted file has the same licence as its source, so write
that licence into the facts.

## Decision

**Give people the conversion, and add no native importer.** The reader in this folder stays an
experiment. No package uses it.

- The way through Blender is as exact as reading directly. What is lost is lost in the FBX file.
- Each program writes FBX in its own way, and there is no description to check a reader against.
  The mistakes are quiet ones, such as a model that is a hundred times too small. Blender already has a
  reader that many people use on many files.
- Scenes and characters need facts that FBX cannot carry, so a file beside the source is needed
  in any case.
- One way in means one place that checks the limits, the licence and the numbers.

Look at this again if one of these is true:

- A studio has files that Blender reads wrong and that it cannot export in another way.
- Somebody has to import on a computer where Blender cannot run, such as a build server with other rules.
- So many files come in that the start of Blender, about a second for each, is in the way.

Then start with [ufbx](https://github.com/ufbx/ufbx) in the import tool, apart from what a game ships, and not with the reader here.

**Gaps.** There were no files from Maya, 3ds Max, MotionBuilder or a shop. Somebody who has these
programs should try one scene and one character before a project depends on this. It ran on Linux
only.
