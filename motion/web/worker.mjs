// Bundled with engine.mjs. A single request owns the whole replay, so cancelling
// the worker also discards its memory, including any unverified partial result.
self.onmessage = async ({data: {wasm, sample, original, other, edit}}) => {
    try {
        const engine = await createMotion(wasm)
        const a = sample ? engine.open(sample) : null
        const base = a?.bytes ?? original
        let b = null
        if (edit?.rule === "retime") b = engine.retime(base, edit.from, edit.ticks)
        else if (edit?.rule === "set") b = engine.setInput(base, edit.ticks, edit.mask)
        else if (edit?.rule === "truncate") b = engine.truncate(base, edit.ticks)
        else if (edit) b = engine.retry(base, edit.rule, edit.ticks)
        else if (other) b = engine.open(other)
        const reports = b ? engine.comparePair(base, b.bytes) : null
        self.postMessage({a, b, ...reports}, [a, b].filter(Boolean).map(run => run.bytes.buffer))
    } catch (error) {
        self.postMessage({error: error.message})
    }
}
