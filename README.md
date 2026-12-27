![Framewake — a game engine in Blood](docs/framewake.svg)

**Run the same game at 30, 60 or 144 Hz. Get the same simulation.**

Framewake is a headless game engine written in [Blood](https://github.com/anomalyco/blood). The simulation advances 60 times per second, independently of how often the screen updates. Run it on one thread or split movement across workers.

[Quick start](#quick-start) · [Engine guide](#engine-guide) · [Tests and benchmarks](#tests-and-benchmarks) · [Roadmap](#roadmap) · [MIT licence](LICENSE)

> **Early development.** Framewake runs a 2D simulation in the terminal. The API is experimental. Rendering, a visual editor and rewind are planned.

## Quick start

The tested setup is **macOS on Apple Silicon** with Xcode Command Line Tools and [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25).

```sh
git clone https://github.com/danjdewhurst/framewake.git
cd framewake
blood run flight.main --release
```

The [flight example](example/main.blood) runs the same two-second route six times. The pilot starts at the origin, moves right by two units per tick, then turns at tick 45 and moves up by three units per tick.

```text
30 Hz | 120 ticks | serial and parallel reached (90, 225)
60 Hz | 120 ticks | serial and parallel reached (90, 225)
144 Hz | 120 ticks | serial and parallel reached (90, 225)
```

Try changing the turn to tick 60. The pilot should finish at `(120, 180)`. The example exits with an error until you update the expected position too.

## Engine guide

| Part | What it does |
| --- | --- |
| [Clock](engine/clock.blood) | Converts elapsed nanoseconds to whole ticks. Caps catch-up work and keeps the remaining time for the next call. |
| [World](engine/world.blood) | Reserves space up front. Stores moving and stationary entities separately. Rejects stale handles when slots are reused. |
| [Schedule](engine/schedule.blood) | Applies velocity changes before movement. A late change or stale handle rejects the whole batch for that tick. |
| [Math](engine/math.blood) | Adds integer vectors and clamps each coordinate at the signed 32-bit limits. |

Keep handles and schedules with the world that created them. Different worlds can issue identical handles. Supply changes in tick order, starting at zero. Within a tick, the last change to an entity wins. Stop before stepping if the batch fails.

The engine currently supports two fixed component layouts. Serial and parallel steps share one movement function. Parallel steps wait for all workers before returning.

## Tests and benchmarks

```sh
blood check
blood lint
blood test --engine native
BLOOD_NO_VERDICT_CACHE=1 BLOOD_THREADS=4 blood test --engine native --release
BLOOD_THREADS=4 blood run movement.main --release
```

The [benchmark](bench/main.blood) compares the production step with a serial packed array. Half of 100,000 entities move. It alternates run order and verifies all positions after each pair. It reports the median of ten timed batches of 100 ticks after two warmup batches. Setup, scheduling input and verification are outside the timer.

## Roadmap

The goal is to make a bug in a running game easy to reproduce. If a character falls through a platform, rewind to the last good tick, try a fix on a separate timeline and replay the same jump. Keep the original run for comparison.

- **Next** — Record inputs and checkpoints. Find the first tick and field where two runs disagree.
- **Playable worlds** — Add rendering, controls, physics and audio.
- **Development tools** — Edit scenes, import assets and reload code while the game runs. Expose the same operations to people and coding agents.

## Contributing

Read [the contributor guide](AGENTS.md) for design principles, verification and commit conventions. Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), for example `fix(clock): retain pending ticks after a pause`.

## Licence

[MIT](LICENSE) © 2026 Daniel Dewhurst
