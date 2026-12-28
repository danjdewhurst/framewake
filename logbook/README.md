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
