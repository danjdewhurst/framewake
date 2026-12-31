# Why did the guards stop?

Both guards hit the north target on tick 2. On tick 3 that target leaves
and a gate closes. The guards hear the south target through the gate.
Neither has a route to it. Both drop the old target and enter **Blocked**
at boundary 4. The behaviour tree skips its strike tests.

## Replay the patrol offline

Use Blood 0.0.25 and Clang in the source checkout. The example needs no
display, account or network.

```sh
set -e
export BLOOD_OFFLINE=1 BLOOD_JOBS=2 BLOOD_THREADS=2
out=$(mktemp -d)
blood build patrol.main --release -o "$out/patrol"
"$out/patrol" check
"$out/patrol" inspect 0
"$out/patrol" inspect 3
"$out/patrol" inspect 9
```

`inspect TICK` accepts input ticks 0 through 10. Read the state, cell,
target and cooldown from the input boundary to the next boundary.
`since` gives the boundary where the output state began. A skipped test
has no result. Candidate range is Manhattan distance. Route length
counts cardinal steps around walls.

| Tick | What to check |
| --- | --- |
| 0 | Both candidates are three steps away. Birth 1/10 wins over 1/20. Both guards step north on a path tie. |
| 2 | Each guard enters Attack and emits one hit on 1/10. |
| 3 | Only 1/20 remains. Both guards hear it through the gate. Neither can reach it. |
| 4–6 | The gate opens. The guards follow different paths. The timers expire on 5. Both strike on 6. |
| 7–8 | Both stay in Attack. The cooldown test fails. Neither emits a hit. |
| 9 | Birth 1/30 replaces 1/20 in the same cell. Each guard emits Ready, Lost 1/20, Acquired 1/30 and Hit 1/30, in that order. |
| 10 | The last target leaves. Both guards return to patrol. |

The [input tape](../decisions/patrol/yard.blood) selects five prepared
scenes over eleven ticks. Each inspection starts at spawn. The serial run
and a second run with reversed guard input and one guard per chunk must
agree at boundary zero and after **every** step through the selected tick.
They compare all guards, decisions and ordered signals. `check` covers
boundaries 0–11. The text command repeats the pure perception query for
the candidate list and checks its selection against the replay.

## Follow a state change

Export a [field cause report](causes.md) for one input tick. Use the
existing reader to follow a sequence in that same file.

```sh
blood build watchtrace.main --release -o "$out/watchtrace"
"$out/patrol" trace 3 > "$out/gate.json"
"$out/watchtrace" changes < "$out/gate.json"
"$out/watchtrace" follow 4 < "$out/gate.json"
"$out/patrol" trace 9 > "$out/replacement.json"
"$out/watchtrace" follow 20 < "$out/replacement.json"
```

In [offline Studio](../studio/README.md#build), choose **Field causes**
from the project menu. Open `gate.json` and select **#4**. Guard 1 changes
from Attack (3) to Blocked (1). Follow #3 to the failed route test, #2
to the empty selection and #1 to one heard target and none seen.

![After, Guard 1 follows a blocked route back to the perception query](decisions-gate-after.png)

Open `replacement.json`, select **All** and choose **#20**. This is
signal 8, the second hit. The chain stays on Guard 2 through the
strike, cooldown, distance, route, selection and perception checks.
**#13** is Guard 1's timer expiry. Its earlier start lies outside this
one-tick report, so the parent is `Missing`.

The optional limit in `trace TICK [LIMIT]` defaults to 32 and accepts
1–1,024. Try `trace 9 1` to retain only the last decision. Following #20
now stops at `Evicted(12)`. Invalid arguments or a failed replay return
exit code 1. A failed output write returns 2. Discard partial output.

[After, inspect Guard 2's hit on a phone](decisions-hit-after.png).

The [adapter](../decisions/patrol/causes.blood) assigns game 404 and run 1.
All fixture births are in that run. Target serial zero means no target.
States are Patrol 0, Blocked 1, Chase 2 and Attack 3. Sequence numbers
order the replay evidence by guard, then the signals by publication order.
Worker completion times are unknown. The trace contains the visited tests,
target writes, state results and signals for the selected tick only.
It omits unvisited tests, individual candidates and earlier ticks.
Studio validates an imported report and labels it unverified.
The example replays a built-in tape. It cannot restore a game from JSON.

## Use the library

Add `decisions`, `engine` and `inspection` to the workspace. Use the package
names `decisions`, `framewake` and `inspection` in your
[dependencies](../decisions/patrol/package.blood). Serial decisions need
no capabilities. Supply a scheduler for the parallel call.

1. Reserve [a scene](../decisions/perception.blood) with
   `decisions.Scene.reserve(move grid, capacity)`. Call `set_targets` with
   the complete live roster before a tick. For a known initial roster,
   `Scene.new(move grid, targets)` also builds the first fields. It reserves
   one field per initial target.
2. Give each target and guard a unique [birth key](inspection.md#share-a-selection-with-a-scene-or-archive).
   Never reassign it. For a 2D world use `Target.resolve(world, keys, handle)`
   with a `framewake.Components<inspection.Entity>` store. Drop missing
   handles. Give replacements new keys even at the same cell.
3. Build `Squad.new(spawns)` once. A `Spawn` supplies an ID, cell, sight
   and hearing radii, attack period in ticks and initial patrol direction.
   Call `squad.step(scene)` or `squad.step_parallel(scene, chunk)` once per
   tick. The parallel call joins all work before returning. Guards can
   share cells. They read the same terrain and targets and do not block
   or damage each other.
4. Read `squad.guards()` and `squad.events()` before the next step. Each
   guard's `body` contains the active state and timer. Its `last` decision
   is absent at spawn. A successful step replaces it with the prior body,
   selection, visited conditions, action, status and transition. Process
   the typed signals in order to apply game-specific effects. A Hit
   identifies the target. The game owns its health and removal policy.

### Write a decision tree

The [guard tree](../decisions/guards.blood) tries to strike or recover
before it tries to chase. If every detected route is blocked, the guard
waits. With no detected target it patrols.

Use [`Node<L>`](../decisions/nodes.blood) with your own typed leaves.
In this [working attack branch](../decisions/patrol/yard_tests.blood),
the selector tries the sequence first. The first tick fails the Ready
test and selects Wait. The next tick reaches Strike.

```blood
@derive(Copy)
priv enum Melee { Ready, Strike, Wait }

test "the attack branch waits one tick and strikes on the next" {
    let tree: decisions.Node<Melee> = .Selector([
        .Sequence([.Leaf(.Ready), .Leaf(.Strike)]), .Leaf(.Wait)
    ])
    let timer = decisions.Timer { remaining: 2 }
    for expected in [decisions.Status.Running, .Success] {
        let _ = timer.tick()
        let status = tree.tick { leaf =>
            match leaf {
                .Ready => decisions.condition(timer.remaining == 0)
                .Strike => { timer.remaining = 3; .Success }
                .Wait => .Running
            }
        }
        assert status == expected
    }
    assert timer.remaining == 3
}
```

`tree.tick` visits leaves from left to right. A sequence stops at the
first Failure or Running result. A selector stops at the first Success
or Running result. Running ends this tick's traversal. Start at the root
next tick. Keep progress in game state.
See [the short-circuit tests](../decisions/nodes_tests.blood).

The [state and signal types](../decisions/events.blood) work separately
from the tree. `State<S>.enter` returns a typed transition only when the
state changes at a later boundary. `Timer.tick` decrements a positive
countdown and returns true only on expiry. Set `remaining` to rearm it or
zero to cancel it. A strike with period 3 on tick 2 is ready again on 5.

Reserve `Signals<E>` with `Signals.new(limit)` for your event type.
Call `begin(tick)` to clear the previous batch. Emit in increasing birth
run and serial order. Within each source the call order is preserved.
A late or invalid source or a full buffer returns false and preserves
the accepted prefix. The squad reserves five slots per guard for Ready,
Lost, Acquired, Changed and Hit. It emits only the applicable events after
all decisions.

### Selection and limits

`Scene.scan` visits every candidate in birth order. Sight follows the
segment between cell centres. Both side cells must be open at a corner.
Hearing ignores walls. The two inclusive range checks can detect the
same target. Choose the shortest [grid route](grid.md) among detected
targets, then the lowest birth run and serial. At distance zero or one
the guard can strike. Otherwise it takes one shortest step. A guard with
no detected target patrols horizontally and turns at a wall.

Each field has the grid's 65,536-cell limit. A scene holds up to 32
fields. Targets at the same cell share a field. On a roster change,
`set_targets` retains every field whose destination is still in use.
A new birth or a change in key order alone needs no breadth-first
search. Each uncached destination needs one. Storage scales with
reserved targets times grid area. Prepare a new scene for terrain changes.
`set_targets` rejects an invalid or duplicate key, an outside or blocked
cell or excess capacity before changing the live fields. Check its result.

A squad rejects duplicate or invalid keys and zero periods. A step with
a guard on a closed or outside cell, overlapping guard and target keys,
an exhausted clock or a zero parallel chunk returns false. This preserves
the preceding boundary, decisions and signals.

## Verify and measure

```sh
blood check decisions decisions/patrol
blood lint decisions decisions/patrol
blood test decisions decisions/patrol inspection engine/grid_tests.blood --engine native
blood test decisions decisions/patrol inspection engine/grid_tests.blood --engine native --release
blood test decisions decisions/patrol inspection engine/grid_tests.blood --engine native --release --guard
BLOOD_THREADS=1 "$out/patrol" check
BLOOD_THREADS=4 "$out/patrol" check
"$out/patrol" profile
```

The [perception test](../decisions/perception_tests.blood) compares sight
with segment projections and route selection with edge relaxation on all
512 three-by-three wall layouts. The [scheduling test](../decisions/guards_tests.blood)
compares 67 guards over 24 ticks with reversed input order and chunks
of one through five. The [example tests](../decisions/patrol/yard_tests.blood)
check every prefix against expected actions, target keys and event counts.

The [profile](../decisions/patrol/profile.blood) uses 128 guards, five
prepared 7 × 5 scenes, 11 ticks and 2,176 signals. It times the production
steps including publication and worker joins. It excludes preparation,
comparison, reporting and I/O. The order alternates. Each result is the
median of nine rounds of 32 runs after two warmup rounds. Both paths must
match after every tick.

Three runs on a shared Linux x86-64 KVM guest with 12 vCPUs reporting
an AMD Ryzen 7 3800X used Blood 0.0.25 `--release`. The median for all
11 ticks ranged from 204,788 to 237,278 ns in serial and from 247,428
to 340,465 ns with two workers and eight guards per chunk. Serial was
faster on this small workload. Both paths recorded zero heap allocations
and zero buffer copies per timed step on the calling thread after warmup.
Each decision chunk also enforces a zero allocation and copy budget on
its executing thread. That budget excludes scheduler work and publication.

For a separate roster measurement, fill a clear 256 × 256 grid with
32 targets at (0, 3) through (31, 3). Replace the lowest serial at the
same cell with the next unused high serial, once per call. Measure
`set_targets` alone on one pinned vCPU. Check all 32 identities, route distances
and the nearest target outside timing. The median of seven alternating
runs (two warmups and nine timed calls per run) fell from 18.22 ms with
fields indexed by sorted position to 1.89 µs with fields indexed by
destination. Both used the same release build settings and recorded
zero calling-thread allocations or buffer copies. This measures a change
of identity. Moving to new cells can still rebuild all 32 fields.
