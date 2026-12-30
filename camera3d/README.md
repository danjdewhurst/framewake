# Eye-relative 3D cameras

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

`project` returns **unclipped** normalized device coordinates (NDC). Near
maps to −1 and far to +1. Nonfinite results return `.None`. A perspective
view also rejects points on or behind the eye plane.

## Switch lenses, resize and pick

Use the same target and pose with either lens. For an orthographic view,
choose a vertical half-span in world units. It stays constant with depth.
Set `half_height` to `pose.distance / lens.scale` to match the perspective
view at the pivot. Both constructors return the same `camera3d.Camera` type.

```blood
let flat = camera3d.Orthographic {
    aspect: 2.0, half_height: 4.0, near: 1.0, far: 17.0, lead: 0.25, rise: -0.125
}
let .Some(editor) = camera3d.orthographic(target,pose,flat) else { return }
let .Some(view) = editor.resize(1200,800) else { return }
let .Some(p) = view.screen(camera3d.vec(7.0,5.0,9.0),1200,800) else { return }
let .Some(ray) = view.pick(p.x,p.y,1200,800) else { return }
let .Some(end) = ray.at(ray.length) else { return }
```

- `resize(width, height)` takes positive i32 drawable dimensions. It returns
  a new camera with the same eye, vertical framing, shifts and planes. Keep
  the previous view if the window is minimized or validation fails.
- `screen(world, width, height)` clips to all six planes. It returns continuous
  pixel coordinates from the top left and NDC depth. It checks axial distance
  even when perspective depth rounds to +1. A 1e−7 margin on NDC and relative
  plane distances covers rounding at a translated eye. Values inside this
  margin clamp to the edge. Occlusion needs a separate test.
- `pick(x, y, width, height)` accepts f64 locations in the closed rectangle
  from (0, 0) to (width, height). Add 0.5 to integer pixel indices for their
  centres. Use the same drawable dimensions for resize, screen and pick.
  `ray(x, y)` accepts NDC directly, with +Y up. Both reject out-of-bounds,
  nonfinite and unrepresentable requests.
- The returned `camera3d.Ray` starts at the near plane. Its direction has unit
  length. Intersect in world space and pass the distance from `ray.origin`
  to `ray.at(distance)`. It returns a world point only for finite distances
  in `[0, ray.length]`. Perspective rays diverge and can travel farther than
  `far - near`. Orthographic rays are parallel and have different origins.
  Both endpoints must project back within 1e−7 NDC and 1e−7 relative axial
  depth. Use `geometry3d.Writer.for_camera` for boxes. For your own
  geometry, select parallel face culling with `view.is_orthographic()`.

## Follow a moving body

Give each body a nonzero lifetime ID. Never reuse a deleted body's ID for
its replacement. Pass the actor and blocking boxes at the selected boundary.
On a seek, restore the game first. Sample the requested orbit for that
boundary, then resolve collision. Never feed the shortened pose back into
the next sample.

```blood
let actor = camera3d.Collider {
    id: 10, lo: camera3d.vec(0.0,0.0,-0.3), hi: camera3d.vec(0.6,1.8,0.3)
}
let wall = camera3d.Collider {
    id: 2, lo: camera3d.vec(-3.0,0.0,-4.0), hi: camera3d.vec(-2.5,4.0,4.0)
}
let a = camera3d.Orbit { yaw: 0.0, pitch: 0.2, distance: 5.0, height: 0.3 }
let b = camera3d.Orbit { yaw: 0.7, ..a }
let .Some(request) = camera3d.blend(a,b,40,60,50) else { return }
let .Some(arm) = camera3d.follow(10,request,[actor,wall],0.25) else { return }
let follow_lens = camera3d.Perspective { aspect: 1.6, scale: 1.7, near: 0.1, far: 50.0 }
let .Some(shot) = camera3d.orbit(arm.target,arm.pose,follow_lens) else { return }
```

`blend(from, to, start, end, at)` uses absolute u64 boundaries. It interpolates
the shorter yaw arc and linearly interpolates pitch, distance and height.
An exact half-turn takes the negative yaw direction.
Outside the interval it holds the endpoint pose. Equal endpoints in time
make an immediate cut. A reversed interval fails.

`follow` raises the target box centre by the requested height. It excludes
the target and sweeps an axis-aligned cube of the supplied positive half-width
to the requested eye. Choose clearance large enough for the near plane.
The first contact limits the arm. Equal contacts prefer the lower ID.
`arm.blocker` is absent in open space. This checks boxes at one boundary
and does not sweep between frames. Invalid bounds, a missing or duplicate
target, or a blocked pivot return `.None`. Choose a spectator view or skip
the draw. Check `screen` if the subject itself must clear the near plane.

## Fit a set of points

With the first perspective example, frame both ends of a movement.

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
`camera.near()` and `camera.far()` return the two axial clipping distances.

`orbit` and `orthographic` reject nonfinite inputs, nonpositive distances,
aspects, scales and half-heights, invalid clipping planes (require
`0 < near < far`) and unrepresentable derived values. Both check that
the height, actual eye offset and both focal directions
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
pivots, invalid inputs and millimetre motion at signed 50 km offsets. Run
`bash experiments/doorway/run.sh` to [compare the same moving actor](../experiments/doorway/README.md)
on native OpenGL and offline Chrome.
