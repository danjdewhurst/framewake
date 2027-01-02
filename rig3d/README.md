# Play and blend a character from Blender

Import one rigged mesh with its clips. Stand, walk, run and act by whole
ticks. The simulation decides where the character is. The clips follow it.

Try the [Lamplighter street](../experiments/lamplighter/README.md) first. It
plays on Linux and in a browser. Its page also shows each clip on its own, the
weights and the marks.
This package is experimental. Retargeting, inverse kinematics and equipment
are not part of it.

## Import the example

Run from the repository root with Blood 0.0.25. This needs no Blender, display
or network.

```sh
set -eu
export BLOOD_OFFLINE=1
out=$(mktemp -d)
blood build rig.main --release --frozen -o "$out/rig"
"$out/rig" check rig3d/lamplighter.glb
"$out/rig" build rig3d/lamplighter.glb "$out/lamplighter.fwc"
"$out/rig" inspect "$out/lamplighter.fwc"
```

- `check` converts a file in memory and prints what is in it.
- `build` writes the pack that a game loads. It reads the new pack back before
  it replaces a file. A file that is refused changes nothing. An update keeps
  the old pack beside the new one and prints its path in `publication.backup`.
  A pack of another project or character is never replaced.
- `restore BACKUP PACK` puts an old pack back.
- Use a private directory with one publisher. Use separate regular files.

## Prepare your character in Blender

1. Use one armature with one mesh. Leave the object of each where it is, without
   a turn or a size of its own. Each joint name must be unique. Every joint
   belongs to one tree with one root.
2. Look along -Y in Blender. The export turns that into +Z with Y up. One
   unit is a metre.
3. Give each point up to four joints. Use plain opaque materials without
   textures. An emission colour makes a surface glow. Shape keys move parts of
   the face or body.
4. Use 60 frames for each second. One frame is one tick. A loop ends with the
   frame that it began with.
5. Add the custom properties `fw_project`, `fw_id`, `fw_source`, `fw_licence`
   and `fw_credit` to the scene, and a unique `fw_id` to each material.
6. Add custom properties to an action where you need them:
   - `fw_loop`: true for a clip that goes round.
   - `fw_travel`: true if the way of the root ahead is a distance, as in the
     next section.
   - `fw_marks`: a list of pairs, a tick and then your number for the event.
7. Export as GLB with normals, skins, shape keys, animations and custom
   properties. Turn off textures, compression and sparse data.

[author.py](author.py) makes the example in an empty Blender process. Use it
as a model for the export settings:

```sh
blender --background --factory-startup --python-exit-code 1 \
  --python rig3d/author.py -- "$(mktemp -d)/export"
```

The importer refuses a file with a reason that names the joint, clip or tick.
For example it refuses two roots, joints in a circle, a joint that the skin
names twice, weights that do not add up, a bind matrix that is not affine, a
shape that is not at zero in the file, a clip that ends between two ticks and a
loop that does not close. A chain of joints may not grow or shrink more than a
thousand times or reach further than 10 kilometres.

## Who owns the position

The game does. A pose never moves a character.

- For a clip with `fw_travel` the importer takes the way of the root along +Z
  out of the pose. It keeps the distance for each tick as a whole number. There
  are 36,000 units in a metre. Up and down stays in the pose. A root that goes
  to the side in such a clip is refused.
- A clip without `fw_travel` keeps all its movement in the pose. It gives no
  distance.
- For walking and running you move the character by your own rules. Pass the
  distance that it really went as `walked`. The legs follow that distance, so
  feet stay on the ground at any speed and stop at a wall.
- A leap is an action that has a distance. `asks` tells how far it wants to go in
  the next tick. Apply your rules, such as walls and water, and move the character
  by what they allow. Do not pass that distance as `walked`.

```blood
let asked = moves.asks(motion)
let to = allowed(x,x+if asked != 0 { asked } else { speed })
let step = moves.step(motion,if asked != 0 { 0 } else { to-x },start) ?? return .None
x = to
motion = step.motion
```

`walked` and `asks` are ahead of the character. Less than zero is backwards.
Turn them into the street with the side that it looks to.

## Move, mark and blend

```blood
let character = rig3d.load(pack)?
let moves = rig3d.Moves.new(character,"idle","walk","run")?
let greet = moves.action(character,"greet",.Some("chest"))?
let hop = moves.action(character,"hop",.None)?
```

- `Moves.new` picks three loops. Walking and running need a distance and the
  same marks at the same parts of their cycles. Both then share one phase, so a
  blend never has two left feet. Running must be faster than walking. Its steps
  may be longer or shorter.
- `Moves.action` adds a clip that plays once. With a joint name it covers that
  joint by half and everything below it in full. Without one it covers the whole
  body. It comes and goes in 8 ticks. Two actions can overlap. A third one at the
  same time does not start, and `Step.started` is false.
- `Motion` is the whole state: 36 bytes of whole numbers. Save it with the tick.
  `accepts` tells whether a motion from a save fits these moves.
- `Moves.step` is the only function that gives events. Each mark comes once,
  in the tick that reaches it. Below half the walking pace the standing clip
  gives its marks. From there on walking and running give theirs. An action that
  another one pushed out gives no more marks.
  Keep the events with their tick in your recording.
- `Figure.show` turns a motion into a pose. It changes no motion and gives no
  event. Show ticks forwards, backwards or in any order. The same motion always
  gives the same pose.
- `Moves.weights` lists each clip with its tick, its weight in thousandths and
  whether it covers only a part. The three loops add up to 1000. An action covers
  that share of everything before it in the list.
- `Figure.clip` shows one tick of one clip for a preview.

`Figure.skin` writes the moved points and the space that they take. It uses no
heap memory, and neither do `show` and `step`. The pose code only adds,
multiplies, divides and takes square roots, so Linux and WebAssembly get the same
bits.

## Limits

| Part | Most |
|---|---:|
| Source file | 32 MiB |
| Joints, and joints for each point | 128, 4 |
| Points and corners | 65,536 and 393,216 |
| Shapes and materials | 32 and 64 |
| Clips, and ticks for each | 64, 3,600 |
| Marks for each clip, and for walking and running | 32, 4 |
| Numbers of all clips | 4,194,304 |

The skin is mixed on the CPU. Turns take the short way between two clips and are
not at an even speed in between. A skin of this kind gets thinner at a joint that
turns far. There are no textures, no layers of actions beyond two and no cubic
keys. Export those as linear keys.

## Check it

```sh
blood test rig3d
blood test rig3d --release
blood build rigprobe.main --release --frozen -o "$out/probe"
python3 -IB rig3d/verify.py "$out/rig" "$out/probe"
```

`verify.py` compares 26 poses with [blender.json](blender.json), which Blender
wrote from its own evaluation of the same scene. All 26 compare each joint and
the bounds. Six of them, the rest pose and one of each clip, also compare a third
of the points. The largest difference is below a hundredth of a millimetre. It
measures how far a foot slides while it is on the ground: at most 8 mm at the
speeds of the clips, and 24 mm at half the walking speed, where standing and
walking mix. It also checks that broken files leave the pack of a game as it is.
