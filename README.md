# Framewake

A game engine written in Blood for inspecting and replaying the decisions behind a frame.

Imagine a character falling through a moving platform. Rewind to the last good tick. Try a change to the collision rule on a separate timeline. Run the same inputs through both versions. Keep the shortest example that still reproduces the failure as a regression test.

## Run the first simulation

Use [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25) on Apple Silicon macOS with the Xcode command-line tools. Run these commands from the repository root.

```sh
blood --version
blood run flight.main --release
```

The [flight example](example/main.blood) moves two units right per tick. At tick 45 it turns and moves three units up per tick. Each run lasts two simulated seconds. Expect 120 ticks and position (90, 225) at 30, 60 and 144 Hz. The process exits unsuccessfully if the serial or parallel result differs.

## Phase 1 contracts

- The host passes elapsed nanoseconds to the [clock](engine/clock.blood). It returns whole 60 Hz ticks up to the caller's limit. Pass zero elapsed time to drain outstanding ticks.
- A [world](engine/world.blood) reserves its maximum population up front. Each entity has an integer position and optional velocity. Removing velocity moves the entity into stationary storage. Arithmetic saturates at the signed 32-bit coordinate limits.
- Keep handles and schedules with their original world. Generations reject recycled slots within a world. Separate worlds can issue identical handles.
- Apply the [schedule](engine/schedule.blood) before each step. The tick number counts completed steps, starting at zero. Changes must be sorted by tick. Within one tick the last change wins. A late or stale change rejects that batch. Stop before stepping on failure.
- Serial and parallel steps use the same movement function. A parallel call joins its workers before returning. The engine has two fixed component layouts and a velocity schedule. General component registration and custom system scheduling remain future work.

## Verify a change

```sh
blood check
blood lint
blood test --engine native
BLOOD_NO_VERDICT_CACHE=1 BLOOD_THREADS=4 blood test --engine native --release
BLOOD_THREADS=4 blood run movement.main --release
```

The [benchmark](bench/main.blood) compares the production step with a serial packed array. Half of 100,000 entities move. It alternates run order and verifies all positions after each pair. It reports the median of ten timed batches of 100 ticks after two warmup batches. Setup, scheduling input and verification are outside the timer.

## Direction

1. Capture checkpoints and inputs. Locate the first differing tick and field.
2. Render a small playable world. Integrate input, audio and physics.
3. Build scene editing, asset import and safe code replacement around the same simulation.
4. Expose editing and inspection to people and agents through shared operations.

These are goals. The engine is early, the API can change and there is no editor yet.

See [AGENTS.md](AGENTS.md) for the product principles and contributor guidance.
