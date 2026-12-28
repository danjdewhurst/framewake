# Logbook

Build with Blood 0.0.25 from the workspace root. Use new output paths.
The shell truncates a redirected file before Logbook can read it.
The optional smoke test uses `timeout` or `gtimeout`.

```sh
mkdir -p target
blood build logbook.main --release -o target/logbook
voyages=$(mktemp -d target/voyages.XXXXXXXX) || exit 1
target/logbook demo 0 > "$voyages/original.json"
target/logbook inspect "$voyages/original.json" 2
target/logbook explain "$voyages/original.json" 1
target/logbook frame "$voyages/original.json" 2 > "$voyages/lantern.png"
target/logbook branch "$voyages/original.json" 2 . > "$voyages/trial.json"
target/logbook compare "$voyages/original.json" "$voyages/trial.json"
logbook/smoke.sh target/logbook
```

A voyage is a regular UTF-8 JSON file of at most 4096 bytes.
For example, `{"tidewatch":1,"district":0,"orders":"NN"}` moves north twice.
Districts run from 0 through 4. Use up to 512 orders. Each dot waits one
turn. N, E, S and W move one cell. The entire recording must play legally.
A blocked move or any order after arrival, capture or timeout is invalid.
The decoder ignores extra fields and rejects duplicate required keys.

Boundary zero is the starting board. Inspect shows the board after the
selected number of orders (default last) and includes the full order string.
Branch keeps that many orders and replaces the rest. Pass `''` to truncate.

Explain shows what happened during one [recorded order](../docs/tidewatch-events.md).
Turn 1 takes the skiff from boundary 1 to boundary 2. A voyage with two
orders has turns 0 and 1. There is no turn 2.

Compare checks cells, game state and World at every boundary from zero
through the first difference or the end of the shorter voyage.
`first_difference` is null when all compared boards match.
`compared_through` includes the differing boundary.
`unmatched_a` and `unmatched_b` count orders beyond `common_through`,
even if comparison stopped earlier.

Frame writes a 456 × 264 PNG at the selected boundary. It uses the same
sprite sheet as the game and samples animation at eight ticks per order.
The other voyage commands write JSON to stdout. A difference is a successful
comparison. Errors go to stderr. Exit status 1 indicates invalid input or
a read failure. Status 2 indicates a stdout write failure.

## Tidewatch assets

Use the same directory and voyage as above. These commands export the
default assets, replace effect 5 with effect 0 and render a frame with the
selected pack. Edit the exported PNG before `set-atlas` to change sprites.

```sh
target/logbook pack > "$voyages/default.twap"
target/logbook atlas "$voyages/default.twap" > "$voyages/atlas.png"
target/logbook effect "$voyages/default.twap" 0 > "$voyages/stroke.wav"
target/logbook set-atlas "$voyages/default.twap" "$voyages/atlas.png" > "$voyages/art.twap"
target/logbook set-effect "$voyages/art.twap" 5 "$voyages/stroke.wav" > "$voyages/trial.twap"
target/logbook frame "$voyages/original.json" 2 "$voyages/trial.twap" > "$voyages/trial.png"
```

Each setter writes a complete new TWAP pack to stdout. Keep the input pack
to undo an edit. Use `frame VOYAGE [BOUNDARY [PACK]]` with an explicit
boundary when selecting a pack. Without a pack, Frame uses the built-in atlas.

Supply regular files. Each PNG or WAV can be at most 1 MiB including metadata.
Use a 96 × 96 noninterlaced RGB8 or RGBA8 PNG without tRNS. Effect indices
run from 0 through 5. Use mono 48 kHz signed 16-bit PCM WAV with 1 to 24,000
samples (up to half a second).

| Index | Effect |
| --- | --- |
| 0 | Paddle |
| 1 | Lantern |
| 2 | Capture |
| 3 | Arrival |
| 4 | Blocked move |
| 5 | Wait |

Use **Logbook → Art & sound → Open pack** in [Tidewatch](../tidewatch/README.md#change-the-art-and-sound) to check the result. **Save pack** in the game writes the same [format](../docs/assets.md#pack-v1-layout). Packs hold decoded samples and pixels. The [shared decoder](../assets/pack.blood) checks the dimensions, counts, total length, version and CRC32 before making an edit available.
