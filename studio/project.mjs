// Only validated documents enter history. Keep the inputs for undo, never
// the frame buffers or 36,001 reconstructed poses of an inactive version.
export const PROJECT_BYTES = 2 * 262144 + 2048

function lockedDocument(doc) {
    Object.freeze(doc.inputs)
    Object.freeze(doc.rules)
    Object.freeze(doc.spawn)
    Object.freeze(doc.size)
    Object.freeze(doc.beacon)
    for (const solid of doc.solids) Object.freeze(solid)
    Object.freeze(doc.solids)
    return Object.freeze(doc)
}

export function createProject(engine) {
    const versions = []
    let state, original, trial, comparison, plan
    function markSaved() { plan = engine.history(plan.history, "save") }
    function prepare(next) {
        if (next.original === original?.doc && next.trial === trial?.doc)
            return {left: original, right: trial, report: comparison}
        return engine.prepare(next.original, next.trial)
    }
    function install(next, {left, right, report}) {
        state = next
        original = left
        trial = right
        comparison = report
    }
    function change(next, runs) {
        if (state && JSON.stringify(state) === JSON.stringify(next)) return false
        const prepared = runs ?? prepare(next)
        const proposed = state ? engine.history(plan.history, "edit") :
            engine.history({cursor: 0, last: 0, saved: 0}, "save")
        if (proposed.evict) versions.shift()
        versions.splice(proposed.history.cursor, Infinity, next)
        plan = proposed
        install(next, prepared)
        return true
    }
    function travel(direction) {
        const proposed = engine.history(plan.history, direction)
        if (!proposed) return false
        const next = versions[proposed.history.cursor]
        const prepared = prepare(next)
        plan = proposed
        install(next, prepared)
        return true
    }
    function demo() {
        const doc = lockedDocument(engine.demo())
        const failed = lockedDocument({...doc, rules: {...doc.rules, grace: 0}})
        change({name: "Harbour crossing", original: failed, trial: doc})
    }
    function blank() {
        const doc = lockedDocument({
            version: 1, spawn: {x: 32, y: 184}, size: {x: 12, y: 16},
            beacon: {x: 435, y: 200}, fall_y: 260,
            solids: [{x: 0, y: 200, width: 480, height: 22}],
            rules: engine.demo().rules, inputs: []
        })
        change({name: "New crossing", original: doc, trial: doc})
    }
    function normalize(doc) {
        return lockedDocument(engine.open(engine.save(doc)))
    }
    function lockedClip(data) {
        const clip = engine.clip(data)
        for (const key of clip.keys) Object.freeze(key)
        Object.freeze(clip.keys)
        return Object.freeze(clip)
    }
    function open(bytes, name = "Imported crossing") {
        if (bytes.length > PROJECT_BYTES) throw new Error("The project exceeds the file size limit.")
        let file
        try {
            file = JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes))
        } catch { throw new Error("Open a UTF-8 JSON project or Crossing recording.") }
        if (file && Object.hasOwn(file, "framewake_studio")) {
            // Use the original bytes. JSON.parse above only selects the
            // format and cannot validate duplicate fields or integer tokens.
            const {project: checked, ...runs} = engine.prepareProject(bytes)
            change({
                name: engine.projectName(checked.name), original: lockedDocument(checked.original),
                trial: lockedDocument(checked.trial),
                clip: Object.hasOwn(file, "clip") ? lockedClip(bytes) : undefined
            }, runs)
            markSaved()
            return {view: checked.view, boundary: checked.boundary}
        }
        const doc = lockedDocument(engine.open(bytes))
        change({name: engine.projectName(name), original: doc, trial: doc})
        markSaved()
        return {view: "trial", boundary: 0}
    }
    demo()
    return {
        get name() { return state.name },
        get clip() { return state.clip },
        setClip: clip => change({...state, clip: lockedClip(clip)}),
        get original() { return original },
        get trial() { return trial },
        get report() { return comparison.world },
        get samples() { return comparison.samples },
        get dirty() { return plan.dirty },
        get canUndo() { return plan.canUndo },
        get canRedo() { return plan.canRedo },
        demo, blank, open,
        rename: name => change({...state, name: engine.projectName(name)}),
        undo: () => travel("undo"),
        redo: () => travel("redo"),
        reset: () => change({...state, trial: state.original}),
        pin: () => change({...state, original: state.trial}),
        keep: doc => change({...state, trial: normalize(doc)}),
        edit: edits => change({...state, trial: lockedDocument(engine.edit(state.trial, edits))}),
        save(view, boundary) {
            return engine.saveProject(state, view, boundary, original.end, trial.end)
        },
        markSaved
    }
}
