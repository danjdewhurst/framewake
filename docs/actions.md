# Digital actions

Give each game action a bit in a `u64`. Map physical inputs to those bits
once at setup. This Blood test maps Left Arrow and A to move left, and
Space to jump. Add it to a package that depends on `framewake`.

```blood
namespace demo

test "either key holds left and a short tap jumps once" {
    let left = 1u64
    let jump = 2u64
    let bindings: Vec<framewake.Binding> = [
        framewake.Binding { source: 80, mask: left },
        framewake.Binding { source: 4, mask: left },
        framewake.Binding { source: 44, mask: jump }
    ]
    let actions = framewake.Actions.new()
    actions.event(bindings, 80, true)
    assert actions.consume().pressed == left

    actions.event(bindings, 4, true)
    actions.event(bindings, 80, false)
    actions.event(bindings, 44, true)
    actions.event(bindings, 44, false)
    let tick = actions.consume()
    assert tick.held == left
    assert tick.pressed == jump && tick.released == jump
    assert actions.consume() == framewake.ActionFrame { held: left }

    actions.event(bindings, 4, false)
    assert actions.consume().released == left
}
```

## Host loop

Pass each transition to `event` in order. Use a positive `i32` source ID
and a separate `bool` for down or up. Repeated downs and stray ups have no
effect. On focus loss, call `reset()` and ignore input until focus returns.
Reset clears held sources and pending edges without generating releases.

Call `consume()` once per simulation tick. Skip it when a display frame
advances no ticks. During catch-up, the first tick receives the pending
edges. Later ticks keep the held bits until another event changes them.
Use `(tick.held & left) != 0` for continuous motion and
`(tick.pressed & jump) != 0` for a single jump. Multiple transitions
within a tick set bits in both edge masks. The masks omit order and counts.

## Binding limits

Use at most 64 distinct sources. A nonzero mask can drive several actions.
Each action stays held while any of its sources is down. Events for unknown,
nonpositive, duplicate or zero-mask sources are ignored. A table longer
than 64 rows ignores all events.

Keep the table and its order fixed until reset. Each event scans the
borrowed rows. The `Copy` state stores one bit per row and three action
masks. Reset before changing bindings so a held row cannot change meaning.
Consumption and reset take constant time. The [native tests](../engine/actions_tests.blood)
check a zero heap allocation and zero buffer copy budget after setup.
