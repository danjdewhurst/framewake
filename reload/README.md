# Change a movement rule during a flight

Pause a flight at boundary 9. Rebuild the acceleration rule and try it from
boundary 2 in the same process. The host keeps the original rule and
recording. Every trial rolls back automatically.

Use Blood 0.0.25 with its native build tools, Bash and GNU coreutils on
64-bit Linux with a loader that supports `RTLD_NOLOAD` and actual library
unloading. Tested on x86-64 with glibc 2.43. Only run trusted local rules.
A native library runs with the same permissions as the game. The host cannot
recover from a crash or hang inside a rule.

## Try an edit

From the repository root, run `BLOOD_OFFLINE=1 ./reload/run.sh --dev --live`.

1. Press Enter at the prompt. The supplied sprint changes horizontal
   position at boundary 3 and ends at (23, 9). Cruise ends at (20, 9).
2. In [sprint/rule.blood](sprint/rule.blood), replace the assignment with
   `s.speed = std.num.clamp(s.speed + s.direction, -4, 4)`. Save the file.
3. Press Enter again. This time both flights match from boundary 0 through 9.
4. Undo your source edit and save. Press Enter to reproduce the difference.
5. Enter **q** or send EOF. The original flight resumes at (19, 10).

The host copies only the current sprint source on Enter. It accepts a
regular file up to 65,536 bytes and gives the compiler 60 seconds.
If reading or building fails, it skips the trial. Fix the source and press
Enter again. A rollback restores the game, leaving your source file as you
edited it. Restart to pick up changes outside that file.

## Verify the example

Run either or both build modes with the supplied source.

```sh
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_NO_VERDICT_CACHE=1
timeout 180s ./reload/run.sh --dev --verify
timeout 180s ./reload/run.sh --release --verify
python3 reload/live_test.py --dev
python3 reload/live_test.py --release
```

The script copies the local engine and example sources into a new private
temporary workspace. Blood requires all member directories below the same
workspace root. The script uses `workspace.in` as that workspace's
`workspace.blood`. It removes the directory on exit. The root workspace
does not run these tests.

The launcher calls `blood check`, `blood lint` and
`blood test reload --engine native` with the chosen build mode. It builds
each library and the host in the same mode. Verification uses a 10-second
timeout for the host. Live mode waits for your edits.
For example, the development builds for sprint and the host use these commands
inside the temporary workspace.

```sh
blood build sprint.step --dev --emit dylib --state-type motion.Step -o sprint.so
blood build reload.main --dev --export-rt --state-type motion.Step -o runner
```

`--verify` checks the supplied sprint result. The optional Python test
runs one live session in a private copy. It changes the source between
prompts and checks a failed build after a successful one, missing and
oversized files, an invalid direction change, a rejection during resume
and recovery to a matching flight.

## What verification checks

1. Load, close and check that the loader released cruise before starting.
   Fly right for five ticks and left for four. Cruise ends at (20, 9).
   Keep the caller's entity ID, the original timeline and a reference copy.
2. Check the generated state ABI sidecar against the host's bytes before
   opening a candidate. Both reads require regular UTF-8 files of at most
   4096 bytes. Resolve `flight_step_v1`. Reject a missing sidecar, wrong
   layout, missing library or missing symbol.
3. Branch at boundary 2, before tick 2. Replace only the branch's future.
   Repeat the pilot commands through tick 8. The rule gets a temporary pair
   of signed 32-bit integers. It must return 1, preserve direction and
   propose a horizontal speed in [-6, 6]. The host records and steps each
   accepted change and replays each completed boundary. Two fixtures first
   fail at tick 5, after three accepted actions. One declines after writing
   to the temporary pair. The other proposes speed 7.
4. Compare worlds from boundary 0 through 9, stopping at the first difference.
   Sprint first changes horizontal position at boundary 3. Swap both the
   rule and timeline, then resume from (23, 9) for one rightward command
   to (23, 10). Restore both originals before unloading sprint.
5. Check all 16 sprint trials for consistent results. After each rejection
   and rollback, check the serialized recording including velocity changes,
   the live world and every replay boundary from 0 through 9. Call cruise
   again. Finally resume cruise with a leftward command to (19, 10) using
   the same entity ID.

## Trust and lifetime

Keep the build outputs unchanged. The sidecar describes the state layout.
It cannot authenticate a binary or verify a function signature. Preserve
the versioned export and function signature in your edits. Rollback covers
ordinary rejected proposals and branch changes only. The same pilot
commands come from the example's fixed input function. The timeline stores
resolved velocities.

Libraries use the host's exported Blood runtime. The decline fixture exercises
a temporary allocation. Only plain data crosses the call boundary. Calls are
synchronous on one thread. A linear owner consumes the handle and discards
the entry address after the last call returns. The host checks unload with
Linux `RTLD_NOLOAD`. Rules must retain no pointers, callbacks, jobs or native
resources. If the loader retains the trial, the session ends before another
build can overwrite it. There is no file watcher, state migration or
real-time deadline.
