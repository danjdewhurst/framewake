# Digital actions

For keyboard, gamepad, pointer and touch mappings, see [named buttons and
analogue axes](#named-buttons-and-analogue-axes). [Play Beacon Bay](../actions/README.md)
to remap controls and replay a Linux run in an offline browser.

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

## Named buttons and analogue axes

The [actionmap package](../actions/map) adds a two-axis controller to
`framewake.Actions`. It needs no device, clock or file access. Use
`Dep { name: "actionmap" }` and keep the ordered names and row meanings
stable for one game schema. This example maps key and pad inputs to the
same action. A tap and a half-speed movement can occur in the same tick.

```blood
namespace demo

test "a pad and a key can both signal" {
    let rows: Vec<actionmap.Button> = [
        actionmap.Button { device: .Key, code: 44, action: 4 },
        actionmap.Button { device: .Pad, code: 0, action: 4 }
    ]
    let .Some(c) = actionmap.Controls.new(1, ["Left", "Right", "Up", "Down", "Signal"], rows,
        actionmap.Axis { name: "Steer", negative: 0, positive: 1 },
        actionmap.Axis { name: "Trim", negative: 2, positive: 3 }) else { assert false; return }
    assert c.button(.Key, 0, 44, true)
    assert c.button(.Pad, 0, 0, true)
    assert c.button(.Key, 0, 44, false)
    c.disconnect(.Pad, 0)
    assert c.stick(1, 0, 575)
    let tick = c.consume()
    assert c.mask("Signal") == .Some(tick.buttons.pressed)
    assert tick.buttons.released == tick.buttons.pressed && tick.buttons.held == 0
    assert c.axis_value(tick, "Steer") == .Some(500)
}
```

Name up to 64 digital actions. Action `i` uses bit `i`. Choose distinct
names for both axes. Each of up to 64 rows binds one nonnegative code in
one device class to an action index. Codes may repeat across classes.
Assign each live instance or contact a slot from 0 to 7 within its class.
On removal call `disconnect` before reusing that slot. Reject stale events
in the host. On focus loss call `reset` instead. It discards all instances,
held controls, axes and pending edges. Require fresh input after resuming.

Pass stick X and Y in thousandths of full travel, positive right and down.
Axes 0 and 1 form the left stick, 2 and 3 the right. `Response` defaults
to the left stick, 15% dead zone and 100% sensitivity. `tune` accepts a
0–95% dead zone and 25–200% sensitivity. Each axis removes the dead zone,
rescales the remaining travel to full range, multiplies by sensitivity
and rounds once to the nearest thousandth, ties away from zero. The
result saturates at ±1000. The strongest stick wins per axis. Equal
opposing values cancel. Held or newly pressed digital directions take
priority on that axis, including a short tap. Opposite directions cancel.
Consume once per tick. Record the returned `Sample` before the next tick.

### Remap safely

Call `rebind(row, code, false)` with a code supported by the host. A
`Conflict` identifies the occupied row and leaves the map untouched. Show
the two action names. Pass `true` only to swap them with player consent.
An applied change clears live input. Applying the same code is a no-op.
`save()` writes FWAM v1. `load(bytes, allowed)` requires the exact schema,
valid settings, supported codes and no collisions. A failed load preserves
even pending taps. A successful load starts with neutral input.

The binary header is `FWAM`, little-endian u32 version and game schema,
then four bytes for dead zone, sensitivity, right-stick selection (0/1)
and row count. Each row adds one little-endian nonnegative i32 code.
Bound reads to `actionmap.MAX_PROFILE` (272 bytes). Change the schema
when the meaning of an action, device code or row changes.
