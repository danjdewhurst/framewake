// Synthetic WPAP with a coloured patch in the falling sprite and
// five distinct effects, all at the maximum permitted sample count.
import {crc32} from "node:zlib"
import {MAX_PACK_BYTES} from "./engine.mjs"

export function customPack(game, magic = "WPAP") {
    const bytes = Buffer.alloc(MAX_PACK_BYTES)
    const audio = 36 + 240 * 24 * 4
    bytes.set(game.assets().subarray(0, audio))
    bytes.write(magic)
    for (let y = 0; y < 12; ++y) {
        for (let x = 0; x < 16; ++x)
            bytes.set([255 - 12 * x, 20 * y, 255, 255], 36 + (y * 240 + 7 * 24 + x) * 4)
    }
    for (let i = 0; i < 5; ++i) {
        bytes.writeUInt32LE(24960, 16 + 4 * i)
        for (let j = 0; j < 24960; ++j) {
            const sample = (j * (17 + i)) % 201 - 100 - i
            bytes.writeInt16LE(sample, audio + 2 * (24960 * i + j))
        }
    }
    bytes.writeUInt32LE(crc32(bytes.subarray(0, -4)), bytes.length - 4)
    return new Uint8Array(bytes)
}
