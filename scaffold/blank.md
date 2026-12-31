# Start a game

Install Blood 0.0.25 and Clang. Run these checks in this directory.

```sh
export BLOOD_OFFLINE=1
blood check
blood lint
blood test --engine native
```

The clock test is the only code in `game/`. Add `.blood` files with
`namespace game` there. Add a `pub fn main()` to run `blood run game.main`.
Only the host needs `.Env` and `.Stdio` for arguments and standard streams.
Keep the tick independent of those capabilities.

All dependencies are local. Read the clock in `vendor/engine/clock.blood`
and drawing operations in `vendor/draw/raster.blood`. There is no player,
editor, asset pack or display dependency.

## Record and retry

1. Implement `workbench.Game` from `vendor/workbench/game.blood`. Define
   a `workbench.Scene` with groups of `inspection.Subject` values.
   Use editable settings for rules and read-only fields for observations.
   A `workbench.Source` holds the settings and one button mask per tick.
2. Create a `workbench.Session` with your scene, source, initial selection
   and a fresh instance ID. Its active run includes boundary zero. Tick 0
   consumes input 0 and produces boundary 1.
3. Use `session.active().encode()` to save the recording. Reopen it with
   `workbench.Session.open` to check every played tick.
   Keep the current session if validation fails.
4. Send `Edit` with the current `session.stamp()`. Read
   `session.comparison()` and save both runs with `session.save_trial()`.
   Send `Discard` to restore the original selection and future.
   Implement `workbench.Trace` to explain a played tick.
