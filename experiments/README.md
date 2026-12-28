# 3D experiments

These packages test choices for [Gantry](https://github.com/danjdewhurst/framewake/issues/80),
a failed jump that a developer can inspect, change and replay. They run
separately from the 2D workspace. Nothing here changes the 2D coordinate
system, recordings or dependencies. The [research plan](https://github.com/danjdewhurst/framewake/issues/72)
tracks the remaining decisions.

## Movement and rendering precision

At 60 ticks per second, the f32 jumper landed one tick late on every
attempt. Both f64 and fixed point landed on time. The fixed grid gives
the controller an exact unit for contact and support tests. Try this
model in the controller and scene experiments.

- Store signed i32 positions at 36,000 units per metre within ±50 km
  on each axis. The grid spacing is 1/36 mm. Keep signed fractional
  remainders in the simulation and in checkpoints. Use i64 intermediates
  and reject out-of-range results before committing a tick.
- Use right-handed axes, +Y up, −Z forward and angles in radians.
  Subtract the camera position before converting to f32. Do not feed
  rendering coordinates back into the simulation.
- Check drift separately from repeatability. Rounding diagonal speed
  once produced a 4.274 mm peak position error in 100,000 ticks, even
  though the recorded words matched on all four builds.

| Question | Reproduction and results |
| --- | --- |
| When do the three candidates disagree with the reference? | [Movement, jumps and platform reversals](numerics/README.md) |
| What happens at the edge of the world? | [Conversions, rotations and projection](coordinates/README.md) |
| Can a rendering adapter use the Blood math package? | [Optional camera-relative probe](math-probe/README.md) |

The first two experiments build offline with local tools. The last one
requires a populated cache for a pinned dependency. A general physics
solver may need its own representation and replay contract.
