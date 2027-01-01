# Offline browser slots

Build with Blood 0.0.25 and `wasm-ld`. With Python Playwright and Chrome
installed, test from the repository root.

```sh
bash .agents/with-scratch.sh bash -e <<'EOF_CHECK'
export BLOOD_OFFLINE=1 BLOOD_WASM_LD="$(command -v wasm-ld)"
blood build saveweb --target wasm32-unknown-unknown --emit cdylib --release -o "$TMPDIR/saves.wasm"
python3 saves/web/test.py "$TMPDIR/saves.wasm"
EOF_CHECK
```

The test embeds the module and adapter in a single HTML file. It opens the
file in disconnected Chrome, saves two slots, reloads, simulates quota and
permission errors, and damages both generations in turn.

To use the adapter, import `slots` from `./slots.mjs` or inline it in the
offline page's module script. For an instantiated Blood module, initialise
its exports once and keep one session per game.

```js
const api = instance.exports
api.__wasm_call_ctors()
const game = api.slot_reset()
if (!game) throw Error("Cannot start game")
const progress = slots(api, game)
const state = progress.load("harbour")
if (state === "recovered") {
    console.warn("One copy failed. Back up both copies before saving.")
} else if (state === "loaded" || progress.create("harbour")) {
    api.slot_play(game)
    if (!progress.save("harbour")) console.warn("Progress was not saved")
} else {
    console.warn("Cannot open or create this slot. Current game kept.")
}
api.slot_drop_session(game) // when closing the game
```

On a fresh session, load before playing. A failed load returns `false`
and leaves the session unchanged. Only `create` requires both keys to
be absent. Use `save` to update a slot deliberately. After recovery,
try the original game version or use `create` with a fresh name to
keep both copies intact.

Use a lowercase ASCII letter followed by up to 31 lowercase letters,
digits, underscores or hyphens. Only one tab should write a slot at a
time. Each slot has two localStorage keys, `framewake.progress.NAME.0`
and `framewake.progress.NAME.1`. Each holds up to 128 bytes as lowercase
hex. Blood selects the newest usable generation. The adapter replaces
only the selected write target with one `setItem` call. It never deletes
the other generation or writes settings.

Keep the same browser profile and file location. Moving a file, clearing
site data or closing a private session can make progress unavailable.
If loading fails, preserve both keys before investigating. Check browser
storage permissions and try the game version that wrote the save. Use a
fresh slot to continue without replacing either copy.
