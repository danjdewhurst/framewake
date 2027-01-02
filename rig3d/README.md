# Play and blend a character from Blender

Import one rigged mesh with its clips. Stand, walk, run and act by whole
ticks. The simulation decides where the character is. The clips follow it.

Try the [Lamplighter street](../experiments/lamplighter/README.md) first. It
plays on Linux and in a browser. Its page also shows each clip on its own, the
weights and the marks. [Towpath](../experiments/towpath/README.md) plays the same
clips on a second rig, and puts feet on a hill and a hand on a moving handle.
[Porters](../experiments/porters/README.md) gives both characters things to carry.
This package is experimental.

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
- `fit SOURCE.glb TARGET.glb MAP.json PACK` gives the clips of one character to
  another. Without `PACK` it only tells how they fit. See
  [below](#give-the-clips-to-another-rig).
- Use a private directory with one publisher. Use separate regular files.

## Prepare your character in Blender

For an FBX file, see [Bring in an FBX file](../experiments/fbx/README.md).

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

## Give the clips to another rig

A map names each pair of joints. Nothing is guessed from a name or a place.

```sh
"$out/rig" fit rig3d/lamplighter.glb rig3d/ferryman.glb rig3d/ferryman.json "$out/ferryman.fwc"
```

The result is a new character: the target, its own clips and then those of the
map. It plays and blends like any other. [ferryman.json](ferryman.json) is a whole
map. This is a part of it:

```json
{
  "project": 720, "id": 9201, "scale": 1.463,
  "joints": [
    {"from": "hips", "to": "pelvis", "moves": true},
    {"from": "arm.L", "to": "upper_arm_l", "aim": true}
  ],
  "leave": ["neck"],
  "limbs": [{"upper": "thigh_l", "lower": "calf_l", "end": "sole_l"}],
  "clips": ["idle", "walk", "run"]
}
```

- **`project` and `id`** name the new character. Do not take those of the source or
  the target.
- **`scale`** is for all distances. Take the ratio of the legs. The report has it
  for each limb.
- **`joints`** has the pairs. A joint of the target turns away from its rest as its
  partner does. With `moves` it also takes the movement, times the scale. Hips do
  that, and a root.
- **`aim`** is for rest poses that differ, such as arms down and arms aside. The
  joint first turns to where the source points.
- **`leave`** names the joints of the source that go nowhere. A joint that is in
  neither list is an error, so you cannot forget one.
- **`limbs`** bring the end of a leg to where the source has it, times the scale. So
  feet stay flat and still, even if thigh and shin have other shares.

The report names the joints of the target that stay at rest, and how much a limb
was too short. A map that does not fit is refused as a whole. The reason names the
joint or the clip, and the pack of a game stays. It refuses an unknown joint, a
joint in two pairs, a joint that moves without `moves`, and a size that changes.
The next pair above a joint must be the same in both rigs, so a head cannot turn
a bag at the hip. Two limbs cannot share joints. The ID must be a new one.

`rig3d.fit(source,target,map)` does the same in your program.
[ferryman.py](ferryman.py) makes the second character.

## Put feet and hands in place

Do this for the picture, after `show`. It changes the figure and nothing that
your rules can see.

```blood
let leg = rig3d.Limb.new(character,"thigh.L","shin.L","foot.L",camera3d.vec(0.0,0.0,1.0))?
...
figure.show(character,moves,motion)
figure.shift(character,hips,camera3d.vec(0.0,lower,0.0))
let left = figure.reach(character,leg,ankle,1.0,.Stand { up }) ?? return .None
```

- `Limb.new` names two parts and their end. The last value is the side to which a
  straight limb bends, such as ahead for a knee.
- `reach` brings the end to a place, relative to the character. `weight` is the
  share of the way, so a hand can come and go without a jump. No part gets longer.
- The result is the distance that is left, in metres. It is above zero if the place
  is too far or too near. The limb then points at it. A place that is not a number,
  or further than 10 kilometres, gives nothing and leaves the pose.
- `.Stand { up }` keeps the turn of the foot and leans it with the ground.
  `.Follow { palm }` keeps the hand on its arm and brings a point of the hand to
  the place.
- `shift` moves a joint and all below it. Move the hips down by what the lower foot
  needs, and then reach with both legs.
- `Plant` keeps a foot where it came down, as a blend of two clips slides it. Make
  the next one in each tick and keep it beside the state of that tick. Then a seek
  shows the same foot.

None of this takes heap memory. Linux and WebAssembly get the same bits.

## A pose from somewhere else

A solver, or your own code, can turn the joints instead of a clip. Then go back to the
clips without a jump. Like `reach`, this is for the picture only.

```blood
if !figure.lie(character,parts) { return .None }
let lies = figure.still()
// In later ticks, after the clip of that tick:
let _ = figure.towards(character,lies,weight)
```

- `parts` has the row of a joint and its place relative to the character, parents first.
  Only the first part also moves its joint. The others just turn, so no limb gets longer.
  A joint without a part stays as it is on its parent.
- A row that is not there or comes twice, axes that are not one metre long and square, or
  a joint with a size change nothing. Then the answer is false.
- `still` keeps the pose of now, and `towards` goes to it by `weight`, from 0 to 1. It
  asks for no memory.

[Hoist](../experiments/hoist/track.md#the-person) lets a person fall and get up with it.

## Give a character things to carry

A socket is a named place on a joint, such as a hand or a back. An item has a grip,
the point that goes there. Both are text files, so you can change them without
Blender. Look at them in [Porters](../experiments/porters/README.md#move-a-socket).

```json
{"project": 720, "id": 9100, "sockets": [
  {"id": 1, "name": "left hand", "joint": "hand.L", "takes": "tool", "y": 0.05, "pitch": 180}
]}
```

```json
{"kinds": [
  {"id": 1, "name": "Storm lamp", "class": "tool"},
  {"id": 3, "name": "Basket", "class": "load", "z": 0.11, "sockets": [
    {"id": 1, "name": "hook", "takes": "tool", "x": 0.265, "y": 0.12}
  ]}
]}
```

- **`id`** is what a save keeps. Never give a number to something else.
- **`takes`** is the class of item that fits. An item can have sockets of its own.
- **`x`, `y`, `z`** are metres. **`yaw`, `pitch`, `roll`** are degrees about Y, X and
  Z, each on the new axes.

```blood
let racks: Vec<rig3d.Rack> = []
racks.push(character.rack(rig3d.read_outfit(sockets)?)?)
let goods = rig3d.read_wares(items)?.goods()?
let gear = rig3d.Gear.new(16)
let lamp = gear.add(goods,racks,1,.Worn { who: 0, socket: 1 })?
let basket = gear.add(goods,racks,3,.Free { x: 0, y: 0, z: 0 })?
gear.move_to(goods,racks,lamp,.Hung { on: basket, socket: 1 })?
```

- `Gear` says who has what. It has only whole numbers, and belongs to the state of
  your game. Keep one for each tick, or work it out again from the inputs.
- A `Place` is a socket of a character, a socket of another item, or `.Free` with
  three numbers of your own. A socket has one item at most.
- `move_to` and `exchange` change all or nothing. They return a `Change` with both
  places for your log. `exchange` swaps two items in one step.
- They refuse a wrong class, a socket that is taken, an item that would hang on
  itself, and a chain of more than four items. The gear stays as it was.
- An `Item` has a slot and a generation. The name of an item that is gone never
  names the next one in its slot.
- `words` and `from_words` are for a save. Words that do not fit together, or that do
  not fit these files, give nothing. They have no checksum, so one wrong word can
  still make another gear that is possible. Put a checksum in your save, as
  [Porters](../experiments/porters/quay.blood) does.

For the picture, after `show` and `reach`:

```blood
let hand = figure.socket(racks[0],1) ?? return .None
let at = goods.held(kind,hand) ?? return .None
```

- `socket` is where a socket is in the pose of now. A joint with a size does not
  make an item larger.
- `held` is where an item is at a socket, and `hook` is where a socket of that item
  is. `Joined.mix` goes from one place to another by the short way, as from a peg
  to a hand.
- When a character or a file comes again, make a new rack and ask `gear.check`. A
  joint that is missing refuses the rack by name. Keep the old ones then.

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
| Sockets of a character or an item | 32 |
| Kinds of items, and items at once | 256, 4,096 |

The skin is mixed on the CPU. Turns take the short way between two clips and are
not at an even speed in between. A skin of this kind gets thinner at a joint that
turns far. A map has one scale for all distances and at most 64 KiB. Limbs have two
parts, and nothing stops a joint at an angle that no knee has. There are no textures, no layers of actions beyond two and no cubic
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
walking mix. It also checks that broken files leave the pack of a game as it is. Then it gives
the clips to the ferryman. His feet slide at most 11 mm at the speeds of the
clips. Five maps and a model without a bone leave his pack as it is.
