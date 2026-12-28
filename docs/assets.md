# Replace a sprite sheet and sound effects

A game can keep one `assets.Pack` beside its renderer and mixer. It owns a
straight RGBA8 sheet and a fixed bank of mono clips. Keep it out of simulation
checkpoints. The package works with bytes in memory on native and Wasm.
The host reads and writes files.

## Tidewatch

Use `tidewatch.Assets.defaults()` for the original art and sounds or
`tidewatch.Assets.decode(bytes)` for a saved TWAP pack. Both return an option.
The [Logbook commands](../logbook/README.md#tidewatch-assets) export the
sheet and each of the six effects, replace them and render a recorded frame.

Tidewatch generates its own defaults in
[assets.blood](../tidewatch/assets.blood). It passes the pixels and clips to
the shared package. The game still defines sprite positions and what each
effect means.

## A 16 × 16 game with two effects

Add `Dep { name: "assets" }` to the game package. Choose a unique four-byte
magic in game code. This example uses `TEST`. Supply 256 pixels in row order
and two nonempty clips in effect index order.

```blood
priv fn defaults(move pixels: Vec<u32>, move clips: Vec<Vec<i16>>) -> Option<assets.Pack> {
    let f = assets.Format.new(b"TEST", 16, 16, 2)?
    assets.Pack.new(f, move pixels, move clips)
}

priv fn load_pack(bytes: [u8]) -> Option<assets.Pack> {
    let f = assets.Format.new(b"TEST", 16, 16, 2)?
    assets.Pack.decode(f, bytes)
}
```

Keep the active pack until loading succeeds. Use `atlas()` for the pixel
view and `clips()` for the mixer. `samples(index)` returns an optional
sample view. Indices start at zero. Refresh views after a successful edit.

Export with `png()` or `wav(index)`. Each returns optional bytes.
`replace_png(bytes)` and `replace_wav(index, bytes)` return false on failure
and leave the pack unchanged. Each successful call takes effect immediately.
For undo or a batch, save `encode()` first. Decode a separate candidate,
apply all edits there and swap it in only if every edit succeeds.

## Limits

- Width and height must be positive. Their product can be at most 9,216.
  Choose 1 to 6 effects.
- Each PNG or WAV can contain up to 1 MiB including metadata. Check file size
  in the host before reading it. Use `f.max_pack_bytes()` for a complete pack.
- Supply a noninterlaced RGB8 or RGBA8 PNG with exactly the configured
  dimensions and no tRNS chunk. Transparent pixels retain their RGB values.
- Supply a nonempty mono 48 kHz signed 16-bit PCM WAV.
  `Format.new` keeps the Tidewatch limit of 24,000 samples per effect.
  Use `Format.with_limit(magic, width, height, effects, max_samples)`
  to set a game-specific limit from 1 to 48,000. The game supplies the
  limit for construction, import and decoding. No pack can override it.
  Use a 16-byte PCM format chunk followed by one data chunk.

## Pack v1 layout

All integers use little endian. The byte sequence is unchanged for Tidewatch.

| Offset in bytes | Contents |
| --- | --- |
| 0 | Four magic bytes (`TWAP` for Tidewatch) |
| 4 | u32 version 1 |
| 8, 12 | u32 width and height (96, 96 for Tidewatch) |
| 16 | One u32 sample count per effect, in index order |
| 16 + 4 × effects | RGBA bytes in row order, then signed i16 samples in effect order |
| Last 4 | u32 CRC32 of all preceding bytes |

The effect count is implicit. Use a new magic for an incompatible layout.
The decoder checks the expected magic, version, dimensions, each count,
exact length and CRC before allocating the sheet or clips. The maximum
length is `20 + 4 × pixels + (4 + 2 × max_samples) × effects`. Tidewatch accepts up
to 324,908 bytes. The two-effect example accepts up to 97,052 bytes.
