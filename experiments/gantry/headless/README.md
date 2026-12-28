# Gantry in a terminal

From the repository root, choose a new output path. The [Gantry build](../README.md)
prepares the isolated workspace with Blood 0.0.25. The resulting CLI runs
offline without SDL or a display.

```sh
bash experiments/gantry/build.sh ./gantry-out
cd gantry-out
./yardcli
./yardcli --record 3 > failed.gtry
./yardcli --inspect failed.gtry 33
./yardcli --inspect failed.gtry 37
./yardcli --retry failed.gtry 4 > cleared.gtry
./yardcli --inspect cleared.gtry 37
```

Grace is 0 through 8 ticks. The retry replays every stored control from
spawn, including those after the original fall. Redirect binary output
to a fresh path. The shell truncates an existing destination before launch.

Inspect accepts a regular [GTRY v1](../TAPE.md) file up to 36,028 bytes.
Boundary 0 is spawn. Boundary 33 shows input 32 leaving the lift.
Boundary 37 shows input 36 filling the jump buffer or launching the actor.
Support describes the start of the step. Contact pairs give low/high body
IDs per axis. Zero means no body. Motion uses 36,000 units per metre and
velocity uses units per second. The final line describes the run at its
last reachable boundary, even when inspecting an earlier step.
