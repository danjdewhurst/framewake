# Replay a jump after changing a Blender deck

The courier lands on the first parcel deck. A new arrow on the surface
makes no difference to the jump. Raise only the collision box by 25 cm
and the courier hits the side. Find the first change with the same
recorded inputs, offline. This [3D experiment](../decision.md) runs
the [Gantry controller](../gantry/README.md) against the box from a
[converted deck](../assets3d/README.md).

## Try the three exports

For the [standalone Linux package](../../release/README.md#gantry-terminal-preview),
follow its [included guide](../../release/gantry.md#find-the-blocked-step).
It already contains `original.gscn` and `trial.gscn`.

### Build from source

From the repository root on Linux x86-64, use Bash, Blood 0.0.25, its
native compiler and linker, and GNU coreutils. Choose a new output
directory. The [Blood importer](../assets3d/README.md) builds all four
packs and verifies their digests offline. Allow local executables under
`~/.cache`, where the build runs the importer. The headless build needs
no display, Blender or Python.

```bash
bash experiments/deckjump/build.sh --headless ./jump-out
cd jump-out
set -C
./deckcli --record original.pack > original.gscn
./deckcli --explain original.gscn visual.pack
./deckcli --revise original.gscn visual.pack > arrow.gscn
cmp original.gscn arrow.gscn
./deckcli --explain arrow.gscn trial.pack
./deckcli --revise arrow.gscn trial.pack > raised.gscn
./yardcli --compare original.gscn raised.gscn
./yardcli --inspect original.gscn 60
./yardcli --inspect raised.gscn 59
```

The two tools read regular files and write to standard output. Use a
**new** filename for each recording. Bash's `set -C` protects existing
regular files from shell redirection. A failed command reports an error
on standard error. The shell may have created an empty output file.
Discard a trial by keeping the original and ignoring the new file.

## Read the result

A boundary is the state after that many inputs. Input 0 starts the jump.
The first trace for a blocked move can differ from the first change to
a contact ID. Landing exactly at a face registers contact even when the
controller allows the full move. The report compares both the requested
and resolved distance on each constrained axis. Distances use 36,000
units per metre. Zero in a contact field means no collider on that side.

| Boundary | Original and arrow | Raised box |
| --- | --- | --- |
| 0 | Gantry spawn before the edits | Same |
| 1 | Deck 90 has top Y 0 | Top Y 9,000 |
| 58 | Front X 162,600 and feet Y 6,960 | Same |
| 59 | Input 58 moves X by 2,700 | The positive X face hits 90 after 1,200 |
| 60 | Lands on 90 | Falls beside the deck |
| 98 | Standing on 90 | Fall ends the run |
| 99–180 | Still on 90 | No observations |

The controller sweeps X before Y. At the start of input 58 the feet
clear the original top but lie below the raised top. The front is 1,200
units short of the edge at X 163,800. The side blocks the horizontal
move before the courier can land. Both recordings retain 180 controls.
Only boundaries 0 through 98 can be compared. Courier and incoming trace
differ at 40 of those boundaries. The other 82 original boundaries are
unpaired.

## Land on the raised deck

Use `raised.gscn` from above or the [packaged example](../../release/gantry.md#land-on-the-same-raised-deck).
Move only the jump press one tick later. Keep the artwork, collision
box, grace and all movement buttons.

```sh
set -C
./yardcli --move-jump raised.gscn 0 1 > later.gscn
./yardcli --compare raised.gscn later.gscn
./yardcli --inspect later.gscn 59
./yardcli --inspect later.gscn 60
```

The courier is higher when it reaches the edge. Input 58 now moves
all 2,700 units on X. Deck 90 stops the descent after 1,260 units.
The courier lands at boundary 59 and stays on 90 through 180. The
original fall still ends the comparison at 98. See the
[press timing rules](../gantry/headless/README.md#move-a-jump-press).

## Keep the investigation

Use the tools built from source above. Save the original deck, the
raised deck and the later jump together at boundary 59. Extract the
landing and check it against the individual recording from the previous
step.

```sh
set -C
./deckcli --study 59 original.pack trial.pack --later > edge.fjmp
./deckcli --inspect-study edge.fjmp
./deckcli --extract edge.fjmp later gscn > reopened.gscn
cmp later.gscn reopened.gscn
./deckcli --extract edge.fjmp revision gobs > fall.gobs
./deckcli --extract edge.fjmp original pack > start.pack
cmp original.pack start.pack
```

Omit `--later` to keep the deck comparison only. Omit the second
pack as well for one jump. The terminal uses the default camera and
sets the timing trial's undo position to the selected boundary by
default. Supply a separate undo position after `--later` if the
original pair ends sooner. This example selects the landing run's
last boundary and restores the two falls at 98 on undo.

```sh
./deckcli --study 180 trial.pack trial.pack --later 98 > tail.fjmp
```

Each role (`original`, `revision` or `later`) can supply a `pack`,
`gscn` or `gobs` file.
The later jump shares the revision pack.

All reads validate the complete [FJMP study](STUDY.md) against a fresh
replay before returning any part of it. Keep individual GOBS files for
comparisons across changes to the simulation.

## Try another deck

Use the [offline converter](../assets3d/README.md) for your local GLB.
Pass the resulting FWA1 pack to `--record`. This launch tests one
static landing box with a fixed approach. Give the box a positive
support ID other than 1. Keep that ID for each revision. Both corners
move by exactly 304,200 units on X (8.45 m). The box must clear the
launch platform and the courier at spawn. A valid placement can still
miss the jump. Mesh and texture data have no effect on contacts.

At input zero, the recipe removes the 23 Gantry bodies and spawns the
stationary launch and landing box. The first control is 17 (+X and jump),
followed by 59 controls of 1 (+X) and 120 of 0. Grace starts at three
ticks. `--revise` replaces the landing box and replays the recording's
controls and grace, including inputs past an earlier fall. General
Gantry scenes and changes to the launch, motion or collision filter
are rejected.

GSCN saves the box and recipe. Keep the packs to see the two meshes
in the [offline jump inspector](../jumpview/README.md).
Store [GOBS observations](../gantry/headless/README.md) for each build
if you need the actual run. Compare a capture to its own recipe across
builds. Use `--compare` for two recipes with different edits.

```bash
./yardcli --observe raised.gscn > raised.gobs
./yardcli --explain-observations raised.gobs raised.gscn
./deckcli --revise raised.gscn original.pack > restored.gscn
cmp original.gscn restored.gscn
```

## Reproduce the checks

From the repository root, run `bash experiments/deckjump/build.sh --check`.
This also needs Python 3.11 or later, `wasm-ld` and Node.js. The script verifies the exported
fixtures, checks and lints the Blood workspace and runs its native tests
in development, release and guarded release builds. It checks GSCN and
GOBS bytes from the Linux tools against release Blood on Linux and
WebAssembly. Each target seeks away and back at all 642 recorded
boundaries across the four runs and checks the courier, incoming trace
and every possible collider against sequential playback. It also tries
to seek beyond each end. The test ABI is absent from the terminal build.
An independent Python writer checks the complete study bytes, every
extraction and rejection of changed observations with valid checksums.
