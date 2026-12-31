# Inspect game-owned state

Use the [inspection package](../inspection/schema.blood) to expose selected
game values at a tick boundary. Mote stores position and lantern bits in
one `mote.State`. Crossing stores a `crossing.Sample` and separate movement
rules. Both [adapters](../inspector/games.blood) use the production step and
paint functions. The command and offline page read the same Blood report.

These are two built-in demonstrations. A report describes one observation.
It cannot restore a run. World checkpoints still exclude game-owned data.
Use [Game projects in Studio](../studio/PROJECTS.md) to keep complete
recordings, stop on a field change and reopen an editable trial.
For complete game recordings with changing rosters, [step through a door
and inspect the new level](scenes.md#check-a-recording).
For a guard's target choice and state changes, [follow a Patrol trace](decisions.md#follow-a-state-change).
Patrol uses game ID 404.

![After, the edited courier misses a jump at boundary 30](inspection-crossing.png)

[After, inspect a Mote trial on a narrow screen](inspection-mote.png).

## Try an edit offline

From the checkout root with Blood 0.0.25 and Clang, run

```sh
export BLOOD_OFFLINE=1
mkdir -p target
blood build inspect.main --release -o target/inspect
target/inspect mote 18
target/inspect crossing 27
```

The second query shows the courier on the departure pier. To set jump grace
to zero at boundary 27 and advance three ticks, use

```sh
target/inspect crossing 27 '{
  "format": 1,
  "at": {
    "version": {"game": 2, "build": 1, "schema": 1, "content": 1},
    "run": 1, "boundary": 27, "revision": 1
  },
  "edits": [
    {"entity": {"birth_run": 1, "serial": 1}, "field": 11, "value": {"U32": {"0": 0}}}
  ]
}' 3
```

At boundary 30 the original Y is 177 px. The trial Y is 190 px. Only
the original jumped. Replace the grace value with 121 to see a refusal.
The command exits 1 with no report. Each invocation opens the same fresh
demo fixture, seeks once and optionally applies a batch and steps. A step
past the end fails. The final step count defaults to zero.

### Open the inspector

With LLVM's `wasm-ld` on PATH, run

```sh
BLOOD_WASM_LD="$(command -v wasm-ld)" blood build inspector --target wasm32-unknown-unknown --emit cdylib --release -o target/inspector.wasm
blood run webexport.main -- inspector
```

Open `target/inspector.html` directly. It includes the game code, art and
licence notices. No server or network connection is required.

1. In **Mote**, set **Position X** to 80 and **Position Y** to 76.
   Select **Lantern 2** in the frame or the entity list. Check **Lit**.
   Choose **Apply 3 edits**, then **Step**. The spirit moves to (82, 74)
   and lights Lantern 1. Lantern 2 stays lit.
2. Choose **Discard trial**. The original is back at boundary 18.
   Try setting X to 80 and Y to 173. The entire batch fails. Choose
   **Clear edits** to remove the draft.
3. In **Crossing**, set **Jump grace** to 0 and press Enter.
   Step three times to see the result above. Values before the arrows
   belong to the original at the same boundary. **+10 ticks** stops
   at the fall at 39. Discard to return to 27.
4. Drag the original timeline or focus it and use the arrow keys.
   Select a pier to see its read-only geometry. **Save JSON** downloads
   the current observation. Switching games preserves each session.
   Closing the page loses unsaved trials.

## Use the Blood API

Add `"inspection"` to your workspace and `Dep { name: "inspection" }` to
your game package. The library needs no capabilities or other packages.
See [the declaration and transaction tests](../inspection/schema_tests.blood)
and [a batch across two component stores](../inspector/components_tests.blood).

1. Build an `inspection.Schema` with `Schema.new(version, run, move subjects)`.
   Supply the live roster, with a name and recording identity per subject.
   Each field has a stable nonzero ID within the subject, component, name,
   unit, kind and edit permission. An empty unit means dimensionless.
   `I32` and `U32` have inclusive bounds. `Bool` carries a flag. `Asset`
   carries a project, stable ID and content revision. Keep device handles,
   loaded textures and callbacks in the host. Read declarations through
   `subjects()`, `subject(id)` and `subject.field(id)`.
2. Assign a nonzero game ID and explicit build, schema and content versions.
   Change the appropriate version when the executable contract, field
   meanings or compatible content changes. The samples use game 1 for
   Mote, 2 for Crossing and 3 for [Watchpost](causes.md). The [paired
   players](../rebuild/README.md#resume-two-active-runners) use 4 for
   Crossing and 5 for Motion. The [Scene builder](../studio/LEVELS.md)
   uses 6 and [Studio Animation](../studio/ANIMATION.md) uses 7.
   The other version numbers start at 1.
   Reject mismatches before interpreting a value.
3. Keep the current `schema.stamp(boundary, revision)` with the game.
   Advance the boundary after each successful tick. Change the revision
   after an external edit or seek, even if the boundary repeats. Use a fresh
   run for a fork or restore. Rebuild the roster after a birth or removal.
4. Reserve `inspection.Snapshot.new(schema.count())` once. Call
   `snapshot.capture(schema, stamp) { entity, field => ... }` with a reader
   that returns an optional typed `Value`. It checks every declared value.
   A failed read, bad type or insufficient capacity preserves the preceding
   complete snapshot and stamp. Inspect `rows()` or `get(entity, field)`.
   Omit capture entirely when inspection is disabled.
5. Compare two snapshots with `left.compare(right)`. The first differing
   field follows the left declaration order. Keys survive reorderings.
   Added and removed observations are distinct. Different versions are
   incompatible. Missing captures or unequal boundaries are unknown.
   Equality covers only the declared values at this one boundary.
6. For an edit, pass the stamp the tool read and one or more typed rows to
   `schema.apply(mut current, mut state, expected, edits, write, valid)`.
   A batch has at most 256 unique destinations. The library checks every
   address, permission, type and range before cloning the editable state.
   Setters must recheck live game handles and resolve asset revisions against
   the game's catalogue. They may only change the candidate. Check joint
   invariants in `valid`. Any refusal returns a `Rejection` without publishing
   the candidate or incrementing the revision. Success returns `.None`,
   replaces the state and increments the revision once. Retain an independent
   original if the user can discard a successful change.

Cloning owned stores costs time and space proportional to their size.
Pass only the required data. Keep editing and JSON outside the tick.
A snapshot reserves two row buffers. Capture walks the declarations once.
Single-key lookups scan linearly. Comparison can be quadratic.

### Share a selection with a scene or archive

An entity key consists of the birth run and a serial. Allocate nonzero
birth serials without reuse. Use increasing nonzero run numbers in a
project. The owner manages this namespace across branches. A surviving
entity keeps its birth key when its live handle changes. A replacement
gets another birth, even at the same placement. A key alone cannot prove
ancestry. Always check the live run and versions before an edit.

For [scene3d](../scene3d/README.md), copy the two recording words at the
picking boundary. These functions work in a package depending on both
libraries. The 2D build has no dependency on the 3D store.

```blood
fn picked(world: scene3d.World, handle: scene3d.Handle) -> Option<inspection.Entity> {
    let key = world.recording(handle)?
    .Some(inspection.Entity { birth_run: key.birth_run, serial: key.serial })
}

fn resolve(world: scene3d.World, id: inspection.Entity) -> Option<scene3d.Handle> {
    world.resolve(scene3d.Recording { birth_run: id.birth_run, serial: id.serial })
}
```

For 2D, retain the opaque `framewake.Entity` alongside the birth key.
Resolve it through the owning world and [component stores](components.md)
on each access. Never derive identity from an array index. For assets,
keep the same project and ID across renames. Change the revision on
reimport. The inspection library does not load assets or allocate IDs.

### Read the report

The [version 1 projector](../inspector/report.blood) emits `subjects`,
typed `rows` and screen-space picking `bounds`. Join by entity and field ID.
Blood encodes a single enum payload at key `"0"`. Copy `format` and `at`
unchanged into a [batch](../inspection/batch.blood) with an `edits` array.
JSON input is limited to 65,536 UTF-8 bytes. Preserve full 64-bit integers
when reading identities. The browser example rejects unsafe JavaScript
integers. The page edits integers and flags. It shows asset keys as
read-only because these fixtures have no catalogue for resolving a new
revision. Blood callers can edit a declared asset with a catalogue check.
Edits require an editable field and an unfinished session.

In a trial, `comparison` describes the first difference from the reconstructed
original at this boundary. `original` contains only the old values for changed
rows. It is empty for an original observation or a matching boundary.
Check `comparison` before drawing a conclusion. A missing comparison is
unknown. This inspector does not record unobserved fields, inputs or events.

## Verify and measure

Use the builds above. Node and Python with Playwright and installed Chrome
are independent test tools. The optional final argument to the browser
test is a new directory for synthetic captures.

```sh
blood check
blood lint
blood test inspection inspector inspector/cli webexport --engine native
blood test inspection inspector inspector/cli webexport --engine native --release
node inspector/test.mjs target/inspect
python3 -IB inspector/play_test.py
target/inspect profile
```

[The benchmark](../inspector/cli/profile.blood) calls the production game
steps directly for the baseline. It also runs the demo session with no
observation, with a reserved snapshot after every step and with a complete
JSON report after every step. All four paths append the complete game state
to reserved storage. Every post-tick sample must match the direct run.
Before timing, the [reference check](../inspector/cli/reference.blood)
reads each value directly from the two games. Every typed snapshot and
decoded report must match that table at every boundary, including zero.
The timer excludes setup, reset, verification, comparison, edits and drawing.
The order rotates. After two warmup rounds each result is the median of
nine rounds of 64 runs, in nanoseconds per complete run.

One measurement used Blood 0.0.25 `--release` on a shared Linux x86-64 KVM
guest with 12 vCPUs on an AMD Ryzen 7 3800X. The production stepping code
is unchanged from `1b1ddfd`. The demo adds session bookkeeping even with
capture off. Use the two session columns to isolate the cost of capture.
Timings can vary with load and compiler inlining.

| Demo | Ticks | Fields | Direct (ns) | Session off (ns) | Session on (ns) | Full JSON (ns) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mote | 124 | 12 | 1,287 | 4,140 | 26,209 | 496,397 |
| Crossing | 341 | 15 | 32,311 | 35,454 | 122,504 | 2,120,512 |

The first three paths recorded zero heap allocations and buffer copies
after warmup. The maximum per run for JSON was 1,240 allocations and 496
copies for Mote, and 3,069 allocations and 1,023 copies for Crossing.
Counters cover the calling thread. The page requests JSON only when
displaying a boundary. The benchmark excludes Wasm and browser rendering.
