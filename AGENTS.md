# Framewake

Framewake is a game engine written in Blood for developers who want to understand what happened in a running game. It should be possible to pause at a broken jump, find the first tick where the character left the platform, change the movement rule and try the same jump again. The original run should still be there.

That is the product test. The [README](README.md) says how far we have got. Keep that distinction clear when describing features.

## What developers should be able to trust

### 1. A tick means the same thing everywhere

A tick advances the simulation once. A frame presents a view of it. A headless run may have no frames. Changing the display refresh rate, opening an inspector or running with fewer workers must leave the same simulation result for the same initial state and inputs.

Pass time and inputs into the simulation. Make random state explicit. Give order-sensitive work a defined order. A table row, a memory address and the order workers happen to finish are poor tie breakers. When a result depends on a platform service, isolate the call and decide what a replay needs to record.

### 2. An experiment must be safe to discard

A developer should be able to try a fix and return to the game they left. Keep the original state until a replacement has passed validation. Reject incompatible data before changing the world. Never reuse a stale handle to identify a different entity. Keep live GPU resources, OS handles and callbacks outside saved game state.

For a future edit command, explain what it changes, what happens on failure and how to undo it. A batch of edits that can fail halfway needs an explicit recovery policy.

### 3. A developer can work offline

A game must run without a model, an account or a network connection. Give a person and an agent the same underlying operations. Keep rules in the engine so examples, tests and future tools can exercise them without a display. When a new interface arrives, check the same success and failure cases through it.

### 4. A frame has a budget

At 60 Hz the whole game has 16.67 ms. Name the workload, hardware, build mode and measurement boundary when reporting performance. Compare the same inputs and check the output. A faster run that skipped work is a bug.

Reserve storage before entering a hot loop. Measure allocations and copies after warmup. State which threads the counters cover. Keep compression, file access and diagnostics out of the tick unless measurements justify the cost.

## Traps worth remembering

- **Recycling a slot.** Check the generation on every public lookup. When a packed row moves, repair the index for the entity that moved. Test removal from the middle and the end.
- **Dropping time.** Use integer time for scheduling. If a host caps catch-up work, retain the debt or report the lost ticks. Test different partitions of the same elapsed time.
- **Overclaiming replay.** Report what was compared and over which interval. A matching final checksum can hide an earlier divergence. A missing comparison is unknown.
- **Unloading live code.** Drain jobs and retire callbacks before closing a module. A successful swap with two integers says little about a world with active native resources.
- **Measuring a different system.** Keep a simple reference implementation in tests where it helps. Exercise the production tick path in the example. Validate both branches of an optimisation.

## Working here

Use Blood 0.0.25. Check the pinned version before investigating a compiler issue. Prefer the installed compiler's `blood guide` to examples from another release. Keep dependencies, test data and generated projects local. Do not import code or assets from research checkouts.

Start at the smallest failing case. Run `blood check`, `blood lint` and native tests in the affected package. Repeat simulation tests with a release build. Run the headless example from the [README](README.md) when an engine change can affect it. Test stale handles, empty worlds and capacity limits when changing storage. For concurrency changes compare serial and parallel state after each tick. Use bounded runs and temporary directories.

Keep tests that protect a contract or reproduce a surprising failure. Report the exact gaps when a platform or device was unavailable. For visible changes use synthetic data and inspect the actual result. Show before and after captures for changed views and an after capture for new views in the pull request. Link each one by its full commit SHA, so it survives branch deletion and later cleanup. Keep an image on `main` only while a guide, test or page uses it.

## Blood-first dependencies

Write application, framework and engine logic in native Blood where practical. Prefer the standard library and official Blood packages. Share 3D simulation rules in Blood across games and hosts.

Keep operating system, hardware and platform calls behind small interfaces. Keep SDL2 and graphics APIs for device access. When changing a host, move duplicated C logic into shared Blood code where practical. Review existing exceptions as you touch them. Preserve safety, correctness, compatibility and performance. Avoid wholesale rewrites.

Keep independent test and comparison tools when they help verify results. Keep build and test dependencies out of shipped runtimes.

For each new non-Blood runtime dependency, name it in the PR. Explain why the available Blood alternatives are insufficient. Identify the affected targets and describe how you tested the interface.

## How to grow the codebase

Keep the simulation small enough to read end to end. Introduce a boundary when two real callers need it or when it keeps a platform effect out of the simulation. Prefer explicit data and typed operations. Avoid a general plugin system until there is a second implementation to support.

Run disposable checks from the repository root with `bash .agents/with-scratch.sh command [args...]`. Put generated projects, test databases and build output under the command’s private `$TMPDIR`. Keep the command in the foreground and stop its servers before it exits. The helper removes that directory on exit. Send interrupts to the foreground process group. A forced kill can leave files behind. For manual runs, remove only scratch directories you created after the last comparison.

Reuse installed SDKs and dependency caches when the check permits it. For cold builds or isolation tests, set cache paths inside the private directory. Copy required evidence to the intended destination before exit. Preserve user files, shared caches and worktrees.

Explain why a constraint exists near the code that enforces it. Put cross-cutting decisions here and runnable instructions in the README. Update stale guidance in place. Keep research notes, local binaries, benchmark scratch output and machine-specific paths out of the repository.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) for every commit. Write a short, imperative summary. Add a scope when it helps readers find the affected area.

- `feat(engine): add checkpoint restoration`
- `fix(clock): retain partial ticks after a pause`
- `test(schedule): cover stale handles in a batch`
- `docs: explain the flight example`

Use `!` before the colon for a breaking change and explain the migration in the body. Keep each commit focused on one change.
