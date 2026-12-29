# Eye-relative perspective camera

`camera3d` is an experimental Blood 0.0.25 package. It needs no host capabilities.
The camera reads a world-space pivot and never advances the game. Gantry, Deck
View and Jump View share it through [Gantry art](../experiments/gantryart/frame.blood).

## Project a label

Include `camera3d` in the workspace and declare `Dep { name: "camera3d" }` in the
calling package. Use the same distance unit for the pivot, orbit, clipping
planes and point.

```blood
let target = camera3d.vec(7.0, 3.0, 9.0)
let pose = camera3d.Orbit { yaw: 0.0, pitch: 0.0, distance: 8.0, height: 2.0 }
let lens = camera3d.Perspective {
    aspect: 2.0, scale: 2.0, near: 1.0, far: 17.0, lead: 0.25, rise: -0.125
}
let .Some(camera) = camera3d.orbit(target, pose, lens) else { return }
let .Some(point) = camera.project(camera3d.vec(7.0, 5.0, 9.0)) else { return }
// The pivot projects to (-0.25, 0.125) before conversion to pixels.
```

Y points up. Zero yaw and pitch look along +X with +Z on the right. Positive
yaw rotates the view towards −Z. Positive pitch looks down. Angles use radians.
`height` raises the pivot above the target. The orbit radius is `distance`.
The lens uses width divided by height for `aspect` and the cotangent of half
the vertical field of view for `scale`. Positive `lead` moves the pivot left.
Positive `rise` moves it down.

`project` returns normalized device coordinates. Check all three components
against [−1, 1] for visibility within the frustum. Occlusion needs a separate
test. Near maps to −1 and far to +1. For a top-left pixel origin use
`(point.x + 1) * width / 2` and `(1 - point.y) * height / 2`. Points on or
behind the eye plane and nonfinite results return `.None`.

## Fit a set of points

With the target, pose and lens above, frame both ends of a movement.

```blood
let ends = [camera3d.vec(7.0, 5.0, 2.0), camera3d.vec(7.0, 5.0, 16.0)]
let .Some(framed) = camera3d.fit(target, pose, lens, ends, 0.8) else { return }
```

`fit` keeps the raised pivot, angles and lens. It computes the smallest distance
at least `pose.distance` that puts every supplied point between the clipping
planes and inside ±`fill` on both NDC axes. Include all corners for objects
with extent. Use `0 < fill <= 1` with both absolute lens shifts below `fill`.
Empty input, invalid values, an impossible far plane or an unrepresentable
fit return `.None`. A second pass checks the actual f64 projection with
1e−10 relative tolerance on fill and clipping distances and 1e−10 absolute
tolerance on NDC depth. If rounding the eye clips a point, the camera can
retreat once by up to 1e−8 of the computed distance. It checks the entire
set again, including the far plane. No pass allocates or copies the buffer.

## Draw geometry

The 16 values in `camera.matrix()` are column-major. Multiply the matrix by
`(world − camera.eye(), 1)` and divide by the resulting W for the same
projection. Subtract the eye in f64 **before** narrowing the position to f32.
The matrix contains no world translation. Use `camera.forward()` for positive
view depth and `camera.right()` for the horizontal axis, even at vertical pitch.

`orbit` rejects nonfinite inputs, nonpositive distances, aspects and scales,
invalid clipping planes (require `0 < near < far`) and unrepresentable derived
values. It checks that the height, actual eye offset and both focal directions
survive rounding in f64. For an f32 renderer call `camera.matrix_f32()`.
It returns `.None` if any coefficient overflows, the depth offset vanishes
or a lens shift distorts a focal axis. The component tolerances relative to
the requested length are 1e−9 in f64 and 1e−6 in f32. The centres of the near
and far planes must map to −1 and +1 within 1e−7 in f64 and 1e−6 in f32.
The pivot and those two centres must also reach the expected screen position
within 1e−7 in f64 and 1e−4 in f32, relative to shifts larger than one.
These probes cover the view axis. Geometry outside the frustum can still
overflow, so check `project` for each label.
Discarding a failed frame leaves the simulation and recording unchanged.

From the repository root run `blood test camera3d --engine native --release`.
The tests include a scalar projection reference, both poles, raised and shifted
pivots, invalid inputs and millimetre motion at signed 50 km offsets.
