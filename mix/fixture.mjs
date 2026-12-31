import assert from "node:assert/strict"

export function music(n, channels) {
    const bytes = n*channels*2
    const wav = Buffer.alloc(bytes+44)
    wav.write("RIFF")
    wav.writeUInt32LE(36+bytes,4)
    wav.write("WAVEfmt ",8)
    wav.writeUInt32LE(16,16)
    wav.writeUInt16LE(1,20)
    wav.writeUInt16LE(channels,22)
    wav.writeUInt32LE(48000,24)
    wav.writeUInt32LE(96000*channels,28)
    wav.writeUInt16LE(2*channels,32)
    wav.writeUInt16LE(16,34)
    wav.write("data",36)
    wav.writeUInt32LE(bytes,40)
    for (let i = 0; i < n*channels; ++i) wav.writeInt16LE((i*53)%32768-16384,44+i*2)
    return wav
}
export function source(bytes) {
    const file = new Blob([bytes])
    const reads = []
    return {size:file.size, reads, slice(start,end) {
        assert(start >= 0 && end <= file.size && end-start <= 16384)
        reads.push([start,end])
        return file.slice(start,end)
    }}
}
