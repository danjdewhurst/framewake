# Collision stage checks

The [stage package and runnable lift example](../../stage3d/README.md)
live in the root workspace. Run `bash experiments/stage3d/run.sh` from
the repository root to test the three 3D packages together in isolation.
The script copies their Blood sources into a temporary workspace, checks
and lints them, then runs native tests in development, release and
guarded release modes.
