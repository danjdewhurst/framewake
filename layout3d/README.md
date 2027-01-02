# 3D scenes that you can edit and use again

`layout3d` is the model behind a 3D scene editor: a project file, copies of
scenes, edits with undo, and handles to move, turn and size. You need Blood
0.0.25. The package has no window, files or device, so a tool, a test and a
game use the same rules.

Try [Setpiece](../experiments/setpiece/README.md). It is a studio page for
two different games, with a Linux player that opens the same files.

## A project has scenes, and scenes have copies

A **thing** has a place, a name and one of three contents: a shape of the
game, a copy of another scene, or nothing. One with nothing groups others.
A thing can be inside another one of its scene.

Your game gives a `Kit` with the shapes that it knows. The package does not
know what they look like or do.

```blood
namespace game

pub fn kit() -> layout3d.Kit {
    layout3d.Kit { game: "orchard", shapes: [layout3d.Shape { key: "tree", label: "Tree" }, layout3d.Shape { key: "wall", label: "Wall" }] }
}

pub fn trees(text: str) -> u64 fails { layout3d.Refusal } {
    let project = layout3d.Project.decode(text,kit())?
    let stage = project.stage(project.start)?
    let count = 0u64
    for i in 0u64..stage.pieces.len() {
        if stage.shown(i) && stage.pieces[i].what == (.Shape { key: "tree" }) { count += 1 }
    }
    count
}
```

`project.stage(scene)` puts every copy in its place. Each `Piece` has a
`path`: the ids from the open scene inwards. `[15, 33]` is thing 33 inside
copy 15. An id is never given twice in a project, so a path means the same
thing after any edit, undo, save and load. `stage.pose(i)` is the matrix in
the world and `stage.forest` goes straight to
[renderer3d](../renderer3d/README.md).

A pick from the renderer belongs to one stage. An `Editor` gives each stage
a new number, so an old pick finds nothing. Give a new editor the
`next_session()` of the one that it takes over from. For a stage of your own
beside it, such as the one of a running game, use `take_session()`.

A copy can differ from its source. Its `changes` hold just the values that
are different, each with the path of the part. All else follows the source.

## Edit with commands

An `Editor` takes one `Command` at a time and either does all of it or
nothing. The reason for a refusal comes back as a `Refusal`, and
`reason()` is a sentence for people.

```blood
namespace game

pub fn plant(mut e: layout3d.Editor, x: f64, z: f64) fails { layout3d.Refusal } {
    let place = layout3d.Place { at: layout3d.vector(x,0.0,z) }
    let edit = layout3d.Edit.Add { what: .Shape { key: "tree" }, name: "Tree", parent: 0, place }
    e.apply(layout3d.Command { at: e.revision(), action: .Edit(edit) })?
}
```

- `at` is the revision that the sender saw. A command for an older one is
  refused as `Stale`. So a click on an old picture cannot change something
  else.
- `.Try(edit)` shows an edit without making it. Use it during a drag. Any
  other action or `cancel()` puts it back.
- `.Undo` and `.Redo` go through the last 100 steps, with the selection.
- `Shift` moves, turns or sizes on the axes of the world or of the thing.
  With a `step` the result is a whole number of steps on those axes, and not
  just the difference. What the tool does not touch stays as it was.
  A size never goes against the change. If the nearest step is larger and you
  make a thing smaller, it keeps its size.
  A number that the tool did not change keeps all its digits, so a copy does
  not get a change that nobody made.
- `Parent` can keep the place in the world or the numbers.
- `Share` makes a scene of a branch and leaves a copy in its place. All
  looks the same after it.
- `keep(text)` says that a file with this text is safe. `dirty()` compares
  with that, and not with what you have edited since. It is also true after an undo that leaves a used id
  behind, since a file must remember that id.

These are refused and change nothing: a thing or a scene inside itself, a
part of a copy that is moved out of it, a scene that is deleted while
another one uses it, a number outside its limits, and a place that would
bend a thing out of square.

## Handles

`stage.handles(path,tool,world,view)` gives the handles of one piece, as
large on the screen from near and far. `hit` finds the one under a pointer.
Give a finger a larger radius. `Drag.start` and `drag.to` turn the way of
the pointer into a `Delta` for `Edit.Shift`. A drag counts from where it
began, so the way in between does not matter. A handle that is seen from
its end or edge is not offered, since a small move would mean a large one.

## Files

`project.encode()` is JSON with one value on each line. The same project
always gives the same text, so a change is easy to read in a diff.
`Project.decode` checks all of a file before you get it. It refuses an
unknown member, as a misspelled one would be lost at the next save. It
refuses a file of another game or a newer version. An edit that would make
the file too long is refused as well, so you can save at any time.

| Limit | Value |
| --- | ---: |
| File | 1 MiB |
| Scenes | 32 |
| Things in a scene | 256 |
| Pieces of a scene with all copies | 2,048 |
| Scenes inside each other | 8 |
| Changes of one copy | 256 |
| Place on each axis, from the parent | 10,000 m |
| Size on each axis | 0.01 to 1,000, or the same below zero |

A place is rounded to a millionth of a metre. Angles are for people only.
The file has the turn as four numbers, so it comes back as it was.

## Limits

- There is one selection. You cannot move several things at once. Put them
  in a group first.
- A part of a copy can have other values, another shape, or be hidden. To
  add a part to one copy only, add it beside the copy.
- Two people cannot edit one project at the same time.
