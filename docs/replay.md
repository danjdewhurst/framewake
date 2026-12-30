# Seek through a recording

Use [`Replay<I, S>`](../engine/replay.blood) to keep typed game inputs
and a snapshot every 120 ticks. The game owns the simulation and defines
what a snapshot must contain. A seek returns a borrowed snapshot and
the inputs needed to reach the requested boundary.

To save those inputs with game-owned checkpoints, ordered events and
original field observations, [keep a game run across builds](game-runs.md).
The offline example seeks through a spawn, deletion and slot reuse.

## Try a seek

Add this test to a package that depends on `framewake`. A cart moves by
two units per tick. At boundary 125 the game needs to replay five inputs.

```blood
test "seek to the fifth tick after a checkpoint" {
    let slots = Vec.filled<i32>(3, 0)
    let .Some(run) = framewake.Replay.new<i32, i32>(240, move slots)
        else { assert false; return }
    let x = 0i32
    for tick in 0u64..240 {
        x += 2
        assert run.record(tick, 2) { saved => saved = x }
    }
    let candidate = 0i32
    assert run.restore_into(125, mut candidate, { cart, saved, start =>
        if saved != start.to_i32() * 2 { return false }
        cart = saved
        true
    }) { cart, dx =>
        cart += dx
        true
    }
    assert candidate == 250 && x == 480
}
```

Reserve `limit / framewake.REPLAY_INTERVAL + 1` slots. Initialize the
first with the state before input zero. Reserve any storage your save
and copy functions need in the other slots. In [Firefly](../starter/game/session.blood)
these hold the world, sensors, actors, score and outcome.
The [Tidewatch Linux player](../tidewatch-player/game.blood) records
orders and the state of the board. Its checkpoints omit routing buffers.
On restore the board updates passable tiles, so undo can close a gate
that opened when the skiff picked up a lantern.

## Keep the original

Before stepping a live game, call `run.can_record(tick)`. This checks the
reserved limit and rejects gaps. A tick inside the recording is writable.
To preserve its future, also require `tick == run.inputs().len()`. Keep
the recording unchanged between this check and the call to `record`.

1. After a successful step, call `record` with the tick that started it.
   Recording over an existing tick removes its future. A tick beyond the
   recorded end or at the capacity limit fails before calling the save function.
2. To edit a separate recording, use `trial.copy_prefix(original, boundary)`
   with a function that copies each checkpoint into a reserved slot. The
   trial gets the inputs before that boundary and every checkpoint through
   it, including the origin. An invalid boundary leaves the trial alone.
3. Call `restore_into` with a separate candidate. An out-of-range boundary
   returns `false` before either callback runs. The first callback must
   validate the checkpoint at `start` and restore the full candidate, even
   at an exact checkpoint. The second applies each input from `start` up
   to but excluding the target. Either callback can stop replay with
   `false`, leaving the candidate partially changed.
4. Swap the candidate into play only on success. To inspect the checkpoint
   and suffix directly, use `seek`. Its window borrows the recording.
   Neither operation verifies earlier inputs. To verify the whole recording,
   replay from zero.

`clear()` drops the recording and keeps the origin and reserved storage.
Start a new replay when the initial state or rules change. Keep the
original rules and input file to reproduce a run across builds.

Save and copy callbacks must complete the entire snapshot. Use
`World.copy_from` and `Components.copy_from` with equal capacities.
Each rejects a capacity mismatch before modifying its destination.
Keep [the world and its stores](components.md) together when replacing
state, including any handles kept by the game.

## Reduce a failing recording

Use [`reduce_inputs`](../engine/reduce.blood) when a long recording contains
a failure you can identify in code. The reducer replaces unnecessary
controls with the neutral value you supply. It keeps every tick, so you
can compare the result with the original at the same boundary.

This test uses a cart that hits a wall when its position reaches three.
The first two moves cancel each other. Removing either one alone changes
the outcome. Clearing both leaves the collision on tick four.

```blood
test "strip unnecessary steering before hitting the wall on tick 4" {
    let controls: Vec<i32> = [-1, 1, 1, 1, 1]
    let reduced = framewake.reduce_inputs(controls.view_of(), 0, 32, { tape =>
        let x = 0i32
        for tick in 0u64..tape.len {
            x += tape[tick]
            if x >= 3 { return .Some(tick == 4) }
        }
        .Some(false)
    })?
    assert reduced.complete && reduced.initial == 5 && reduced.remaining == 3
    assert reduced.inputs[0] == 0 && reduced.inputs[1] == 0
    assert reduced.inputs.len() == 5 && controls[0] == -1
}
```

Each probe calls your predicate with a borrowed tape. Start a fresh
simulation with the same map, rules and random seed. Return `.Some(true)`
only for the same failure. Check the event, tick and target when they
matter. Return `.Some(false)` for other outcomes, including an earlier
collision. Return `.None` if you could not run the test.

The budget counts predicate calls, starting with the unmodified input.
Zero gives `NoBudget`. If the source lacks the failure, the call fails
with `NotReproduced`. A replay error at any point gives `ReplayFailed`.
The reducer never writes to the source. Keep your live state outside the
predicate and save a successful result to a new file.

The reducer tries the whole tape, then shorter contiguous ranges from left
to right. It skips empty ranges and repeats single-tick probes after
successful removals. It keeps two counts of non-neutral samples,
`initial` and `remaining`. A sample with two buttons counts once.

If the budget runs out, `complete` can be false. The returned tape
still reproduces the failure. When `complete` is true and the predicate
is deterministic, clearing any one remaining sample loses the failure.
A different combination of removals could produce a smaller case.
