// Synthetic WPAP with one opaque magenta pixel in the falling sprite and
// five distinct effects, all at the maximum permitted sample count.
import {crc32} from "node:zlib"
import {MAX_PACK_BYTES} from "./engine.mjs"

export function customPack(game, magic = "WPAP") {
    const bytes = Buffer.alloc(MAX_PACK_BYTES)
    const audio = 36 + 240 * 24 * 4
    bytes.set(game.assets().subarray(0, audio))
    bytes.write(magic)
    bytes.set([255, 0, 255, 255], 36 + 7 * 24 * 4)
    for (let i = 0; i < 5; ++i) {
        bytes.writeUInt32LE(24960, 16 + 4 * i)
        bytes.writeInt16LE(-100 - i, audio + 2 * 24960 * i)
    }
    bytes.writeUInt32LE(crc32(bytes.subarray(0, -4)), bytes.length - 4)
    return new Uint8Array(bytes)
}
