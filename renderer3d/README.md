# Draw and pick a scene from Blood

Use this package to present several copies of the same object, each with
its own transform and selection. It has no display, clock or file access.
[Lookout](../experiments/lookout/README.md) draws two games and an empty
scene with the same Linux and offline web hosts. Run the renderer tests
alone with `blood test renderer3d --engine native` on Blood 0.0.25.

## Prepare the scene

Add `renderer3d`, `scene3d`, `camera3d` and `geometry3d` to the workspace
and to your game dependencies. Keep the following data outside saves.

1. Reserve a [mesh](../geometry3d/README.md) per shape. Publish local
   vertices and optional indices. Give every slot a fresh owner number.
2. Map each zero-based model number to a `renderer3d.Model`. Give it
   the mesh slot, its live key, an RGB tint and a surface number. Several
   models can share a shape. Provide a new binding after replacement.
   An in-place vertex patch keeps the key.
3. Create a [forest](../scene3d/instances.blood) with
   `scene3d.Forest.create(session, capacity)`. Issue a different nonzero
   session for each forest whose selections could meet. A clone would
   accept the same handles. Use new placements for independent copies.
4. Instantiate a nonempty slice of `Part` values. The first part is the
   root. Every other part refers to an earlier part by one-based number.
   The tree gets consecutive addresses from `Placement.first` through
   `first + parts.len() - 1` within 1 to capacity. The entire range must
   be free. Parent the root under a live instance or attach it to a body.
   The body contributes its translation in metres. An empty
   `scene3d.World.new(run,0)` suffices for an unattached scene.

This example places two copies of model zero in one tree. Reuse the
parts at other addresses to make independent pairs.

```blood
pub fn pair(mut scene: scene3d.Forest, world: scene3d.World,
            first: u32) -> Option<scene3d.Instance> {
    let offset = scene3d.Affine { t: scene3d.Vector { y: 2.0 } }
    let parts = [
        scene3d.Part { mesh: .Some(0) },
        scene3d.Part { parent: 1, mesh: .Some(0), local: move offset }
    ]
    scene.instantiate(world,scene3d.Placement { first },parts)
}
```

## Change a pose

Keep the returned `Instance` for selection. Use `resolve(address)` only
to look up the *current* occupant. Releasing a leaf retires its handle
even when the address is reused. `subject(world,instance)` finds an
attached ancestor's recording identity, if the body is still live.
Rebuild attachments after a restore. A missing body hides the subtree.

- `transform(world,instance,local)` checks the derived pose of every
  descendant before committing. The matrix has three basis columns and
  a translation. Use metres, radians and positive Y up.
- `adopt(world,instance,parent,keep)` rejects a cycle or moving an
  attached root. Keep the local matrix with `.Local`. Choose `.World`
  to preserve all world poses within the [numeric limits](../experiments/scene3d/README.md#visual-edits).
  Pass `.None` for no parent. Keep-world allocates temporary comparison
  storage. Do this outside the tick.
- `display(instance,false)` hides a subtree. `release(instance)` removes
  one leaf. Save prior local values, parent and visibility or the removed
  definition to undo an edit. A refused operation leaves the previous
  publication intact. Several operations have no combined rollback.

After edits or simulation changes call `scene.sync(world,false)` before
reading `pose`, `shown`, `draw_at`, drawing or picking. A visual edit
invalidates publication until sync. A simulation change needs an explicit
sync even when `ready()` is true. Passing true recomputes every pose.

The shared stream uses f32 positions. Instance edits check every derived
world basis component against ±1e18 and each translation against ±1e38.
Render and pick check local mesh bounds against ±1e18 and the eye against
±1e38. Three products and two origins then fit in one f32 value. These
limits prevent overflow. For precision use local coordinates near zero
and place the camera close to the action. A mesh patch can exceed this
renderer’s range even when the standalone mesh accepts it. Check the
local bounds before publishing such a patch.

## Draw one frame

Build a [camera](../camera3d/README.md) for the actual drawable aspect.
Reserve `32 + 10 * maximum_corners` f32 words before the first frame.
Call `renderer3d.render(scene,camera,meshes,models,mut out)`. On `.None`
discard the entire scratch buffer. It may contain a partial draw.
`.Some(0)` is a successful clear. Otherwise submit the returned vertex
count in ascending authored address order. Keep the first opaque surface
on a depth tie with the default `LESS` test. Each index expands to one corner. Reflected transforms
reverse winding and normals use the inverse transpose.

The first 16 words hold the column-major eye-relative matrix. The next
four vec4s hold eye and time, game subject and status, forward and vertical
scale, then right and aspect. The optional `geometry3d.Uniforms` supplies
time, subject and status. The vertex stream uses the existing
[writer layout](../geometry3d/README.md#write-blocks-and-beams). The
surface number occupies the material word. Both tint and surface must
fit in 24 bits. This simple host omits UVs and custom attributes.
For direct indexed uploads with those channels see the
[mesh comparison](../experiments/mesh3d/README.md).

Use `renderer3d.pick(scene,camera,meshes,models,x,y)` on the same
publication. Convert the pointer to −1 through +1 on each axis with +Y
up. The ray starts at the near plane and ends at the far plane. It checks
both sides of each visible triangle. `.None` rejects an invalid request
or binding. A valid result with no hit is a miss. A hit gives the
instance, triangle number, world position and metres from the ray origin.
Equal distances prefer the lower authored address, then triangle index.
This is geometric selection. It does not sample shader opacity, depth
quantisation or multisample coverage. Both draw and pick visit every
visible corner. Large scenes will need culling.
