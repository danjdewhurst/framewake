# Replace a flight rule and undo the flight

This example runs one trusted Blood host on 64-bit Linux. It loads two local
movement rules built before launch. It keeps the original flight and rule
available while it tries a different acceleration.

## Run

Use Blood 0.0.25 with its native build tools, Bash and GNU coreutils. From
the repository root, run either or both commands below.

```sh
export BLOOD_OFFLINE=1 BLOOD_THREADS=2 BLOOD_NO_VERDICT_CACHE=1
timeout 180s ./reload/run.sh --dev --verify
timeout 180s ./reload/run.sh --release --verify
```

The script copies the local engine and example sources into a new private
temporary workspace. Blood requires all member directories below the same
workspace root. The script uses `workspace.in` as that workspace's
`workspace.blood`. It removes the directory on exit. The root workspace
does not run these tests.

Each run calls `blood check`, `blood lint` and
`blood test reload --engine native` with the chosen build mode. It builds
each library and the host in the same mode, then runs `timeout 10s ./runner`.
For example, the development builds for sprint and the host use these commands
inside the temporary workspace.

```sh
blood build sprint.step --dev --emit dylib --state-type motion.Step -o sprint.so
blood build reload.main --dev --export-rt --state-type motion.Step -o runner
```

`--verify` checks the supplied sprint result. To try another rule, edit
[sprint/rule.blood](sprint/rule.blood) and run `./reload/run.sh --dev`.
For example, use `std.num.clamp(s.speed + s.direction, -4, 4)` to match
cruise. The host then reports a match through boundary 9.

## What the host checks

1. Fly right for five ticks and left for four. Cruise ends at (20, 9).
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
5. After each rejection and each of 16 rollbacks, check the serialized
   recording including inputs, the live world and every replay boundary
   from 0 through 9. Call cruise again. Finally resume cruise with a leftward
   command to (19, 10) using the same entity ID.

## Trust and lifetime

Use only trusted local code and unchanged build outputs. The sidecar describes
the state layout. It cannot authenticate a binary or verify a function
signature. Native code can crash, hang or corrupt the host. Rollback covers
ordinary rejected proposals and branch changes only.

Libraries use the host's exported Blood runtime. The decline fixture exercises
a temporary allocation. Only plain data crosses the call boundary. Calls are
synchronous on one thread. A linear owner consumes the handle and discards
the entry address after the last call returns. The host checks unload with
Linux `RTLD_NOLOAD`. Rules must retain no pointers, callbacks, jobs or native
resources. There is no file watcher, state migration or real-time deadline.
