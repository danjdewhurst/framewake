# 3D compatibility and release checks

**Experimental preview.** The current targets are Linux x86-64 and offline
Chrome with WebGL 2. The editor runs in Chrome. Linux also has a native
Gantry player and command-line tools. Minimum hardware, sustained 1080p
performance and compatibility across future releases remain unverified.
The [2D release checklist](../docs/stability.md) is independent.

WebGL 2 is the only browser backend. [WebGPU was tried](webgpu/README.md#the-decision)
with the same games. It gave the same pictures and no gain on a machine
without a graphics card. Save a comparison from that page on real cards
before you open the question again.

## Try a project

- [Studio 3D](studio3d/README.md) edits one Relay station. Compare a missed
  jump, import one converted deck and export a standalone browser game.
  A recording holds up to five minutes of controls. Keep the notices
  with exported games.
- [Skyhook](../scaffold/skyhook.md) is an editable Blood starter. Use
  `framewake new "My lift" --template skyhook` with the full generator.
  Run it in a terminal without a graphics device.
- [Gantry](gantry/README.md) plays the same cargo route on Linux and
  the web. Use its inspector to change a platform, rule or jump press.
  Its files and course are separate from Relay.
- [Lookout](lookout/README.md) shows simplified views of Gantry and
  Blood Rush recordings using one [Blood renderer](../renderer3d/README.md).
  Change the projection or pick a triangle in either game without Studio.

- [Longshore](longshore/README.md) loads a long level in squares while a
  courier runs through it. Use it to check a loading budget, batches,
  culling and levels of detail on your device.

## Choose a movement model

Use the [controller](../controller3d/README.md) at 60 ticks per second.
Keep gameplay on its integer grid. Use a separate query for each concurrent
caller. Publish a tick only when the whole step succeeds.

| Level | API | Constraint |
| --- | --- | --- |
| Static boxes with translating platforms | [CollisionMap](../controller3d/README.md#add-a-large-static-level) | Static boxes use a spatial index. Up to 32 moving boxes share their ID space. |
| Several upright actors | [Group](../controller3d/README.md#move-several-characters-together) | Each actor sees at most 32 other actors and moving boxes combined. Collision ID sets priority. |
| Stairs and slopes | [Terrain](../controller3d/README.md#walk-on-stairs-and-slopes) | One upright actor, static geometry and four ramp directions. |
| A rotating platform | [Turntable](../controller3d/README.md#ride-a-rotating-disk) | One upright actor, one fixed-axis disk and static boxes. Movement follows X, Z and Y in order. Save the ride anchor. |

These APIs do not combine into a general rigid body solver. Keep the
[stage](../stage3d/README.md) and its live handles local to each run.
Retain the old collision map and rules when branching a recording.

## Keep evidence across builds

Save the original project before accepting a trial. Keep the source
revision, compiler version, collision data and controls with it.

| Workflow | Replay on compatible code | Preserve observed results |
| --- | --- | --- |
| Studio | Open the original `.fws` project. | [Capture a .sobs file](studio3d/README.md#check-replay-after-changing-the-simulation) with the old tool. Compare with the new tool. |
| Gantry | Open the [flight](gantry/TAPE.md) or [edited scene](gantry/SCENE.md). | [Record and compare .gobs](gantry/OBSERVATIONS.md) for the scene. |
| Blender deck | Keep the source GLB and the exact converted pack. | [Reimport in a private directory](assets3d/README.md#reimport-a-changed-export) and keep the previous pack for rollback. |

Record the first differing boundary and field. Report the last compared
boundary for each run. Leave missing controls and failed comparisons
unknown. A matching replay says nothing about rendering or input latency.

## Check a release candidate

Start at the repository root with Blood 0.0.25. Use a clean commit for
the [offline kit check](../release/README.md#studio-3d-offline-preview).
Before disconnecting, install the [Gantry regression tools](gantry/README.md#check-playback-without-a-display),
including Clang, `wasm-ld`, Node.js and Python 3.10 or later. Provision
the archive dependencies, Chrome and uv. Cache Playwright for uv.

```sh
bash experiments/gantry/build.sh --regression
bash experiments/studio3d/build.sh --check
bash release/test_studio3d.sh
```

The first check runs without a display. The second compares native
observations with reverse Wasm seeks and exercises the browser editor.
The third builds the kit twice and checks the extracted files. Keep
failures and the exact build revision with the test results.

### Physical devices

The [M4 Pro Chrome baseline](qualification/2026-12-30-m4-pro.md) records
six 1080p deliveries and the limits of that short browser test.

Install the [Linux build prerequisites](gantry/README.md#build-and-run).
Choose a new output directory. Build the probes from the repository root.

```sh
bash experiments/gantry/build.sh --display-test ./display-out
cd display-out
```

Use [the display guide](gantry/bench/DISPLAY.md) on an integrated GPU
and a discrete GPU. Record the model, driver, browser, display settings
and build. Keep separate reports for Linux and Chrome.

1. Run the same 1,286-tick delivery at least three times per host at
   1920 × 1080. Check the actual drawing dimensions and renderer. Compare
   frame intervals with the 16.67 ms budget. Report timing coverage,
   p95, p99, worst stalls and missing GPU samples. The single-delivery
   reporter discards 60 warmup frames and uses nearest ranks among
   available samples in each column.
2. Run the [eight-hour Linux soak](gantry/bench/DISPLAY.md#repeated-1080p-playback)
   separately. Verify every delivery and inspect the memory trend after
   warmup. This probe waits for graphics completion each frame. Keep
   asynchronous timing results separate.
3. Test graphics interruption and recovery with a trial open. Compare
   the recording and selected tick before and after. Measure input to
   visible response with external equipment. Software rendering and
   simulated time cannot qualify a device.

### Independent developer test

Give a developer the extracted kit and its quick start. Have them work
offline without coaching. Ask them to locate the missed press, discard
a trial, replace the deck and finish their exported game. Have them
reopen the saved project and compare its capture. Record where they
needed help, any lost work and whether the original remained available.
Repeat with an independently authored [Blender deck](assets3d/README.md#make-a-first-deck).
Automated fixture tests do not establish that independent projects work.
