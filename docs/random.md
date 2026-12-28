# Reproduce a random stream

Use a separate `framewake.Random` for each part of the game that needs a
repeatable sequence. All `u64` seeds work, including zero. The caller supplies
the seed. The stream reads no clock or system entropy. Use it for games only.

```blood
let gameplay = framewake.Random.new(0)
assert gameplay.below(10) == .Some(3)
let saved = gameplay.state
let branch = gameplay
assert branch.below(0x80000001u32) == .Some(2_022_422_695)
assert gameplay.state == saved
let replay = framewake.Random.new(saved)
assert replay.below(0x80000001u32) == .Some(2_022_422_695)
```

## Checkpoint and replay

`Random` is a Copy value. A copy starts at the same position and advances
independently. For different sequences, assign distinct, recorded seeds to
level generation, gameplay and cosmetic effects. Drawing a frame must never
advance a simulation stream.

The game owns these streams outside `World`. A world checkpoint alone does
not save them. At a tick boundary, save each simulation stream's `state` as
a `u64` alongside the matching checkpoint. Restore each with
`Random.new(saved)` before the next tick. Save the state even if you know the
tick count. One bounded request can consume several words.

Replay with the same algorithm, inputs, call order and limits. When several
entities share a stream, draw in a stable order such as entity ID order.
Worker completion order can change which entity receives each result.

## Sequence contract

`next()` implements SplitMix64. Add `0x9e3779b97f4a7c15` to the state and
copy the updated state into `z`. Apply these steps in order. Addition and
multiplication wrap modulo 2^64. Right shifts fill with zeros.

```text
z = (z XOR (z >> 30)) * 0xbf58476d1ce4e5b9
z = (z XOR (z >> 27)) * 0x94d049bb133111eb
return z XOR (z >> 31)
```

From seed zero, four consecutive calls to `next()` give these hexadecimal
words. The state column shows the word to save after each call.

| Call | Result | State |
| --- | --- | --- |
| 1 | `e220a8397b1dcdaf` | `9e3779b97f4a7c15` |
| 2 | `6e789e6aa1b965f4` | `3c6ef372fe94f82a` |
| 3 | `06c45d188009454f` | `daa66d2c7ddf743f` |
| 4 | `f88bb8a8724c81ec` | `78dde6e5fd29f054` |

`below(0)` returns `.None` without advancing. For a positive `u32` limit,
take the high 32 bits of each successive word until the candidate is at
least `2^32 % limit`. Return `.Some(candidate % limit)`. The accepted range
contains a whole number of groups of size `limit`, so each result from zero
through `limit - 1` has the same number of candidates. Even `below(1)`
consumes one word. In the example above, the branch rejects words 2 and 3
and accepts word 4.
