// Bundled with engine.mjs. A single request owns the whole replay, so cancelling
// the worker also discards its memory, including any unverified partial result.
self.onmessage = async ({data: {wasm, sample, original, other, edit}}) => {
    try {
        const engine = await createMotion(wasm)
        const a = sample ? engine.open(sample) : null
        const base = a?.bytes ?? original
        const b = edit ? engine.retry(base, edit.rule, edit.ticks) : other ? engine.open(other) : null
        const reports = b ? engine.comparePair(base, b.bytes) : null
        self.postMessage({a, b, ...reports}, [a, b].filter(Boolean).map(run => run.bytes.buffer))
    } catch (error) {
        self.postMessage({error: error.message})
    }
}
