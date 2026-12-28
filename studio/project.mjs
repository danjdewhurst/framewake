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

export function projectName(text) {
    if (typeof text !== "string") throw new Error("Invalid project name.")
    const name = text.trim()
    if (!name || [...name].length > 60 || /[\u0000-\u001f\u007f\ud800-\udfff]/u.test(name))
        throw new Error("Use a project name of 1 to 60 characters.")
    return name
}

export function createProject(engine) {
    const past = [], future = []
    let state, original, trial, comparison, saved
    function prepare(next) {
        const left = next.original === original?.doc ? original : engine.run(next.original)
        const right = next.trial === trial?.doc ? trial : engine.run(next.trial)
        const report = left === original && right === trial ? comparison : engine.comparisons(left.doc, right.doc)
        return {next, left, right, report}
    }
    function install({next, left, right, report}) {
        state = next
        original = left
        trial = right
        comparison = report
    }
    function change(next) {
        if (state && JSON.stringify(state) === JSON.stringify(next)) return false
        const prepared = prepare(next)
        if (state) past.push(state)
        if (past.length > 32) past.shift()
        future.length = 0
        install(prepared)
        return true
    }
    function travel(from, to) {
        if (!from.length) return false
        const prepared = prepare(from.at(-1))
        from.pop()
        to.push(state)
        install(prepared)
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
    function open(bytes, name = "Imported crossing") {
        if (bytes.length > PROJECT_BYTES) throw new Error("The project exceeds the file size limit.")
        let file
        try {
            file = JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes))
        } catch { throw new Error("Open a UTF-8 JSON project or Crossing recording.") }
        if (file && Object.hasOwn(file, "framewake_studio")) {
            // Use the original bytes. JSON.parse above only selects the
            // format and cannot validate duplicate fields or integer tokens.
            const checked = engine.openProject(bytes)
            change({
                name: projectName(checked.name), original: lockedDocument(checked.original),
                trial: lockedDocument(checked.trial)
            })
            saved = state
            return {view: checked.view, boundary: checked.boundary}
        }
        const doc = lockedDocument(engine.open(bytes))
        change({name: projectName(name), original: doc, trial: doc})
        saved = state
        return {view: "trial", boundary: 0}
    }
    demo()
    saved = state
    return {
        get name() { return state.name },
        get original() { return original },
        get trial() { return trial },
        get report() { return comparison.world },
        get samples() { return comparison.samples },
        get dirty() { return saved !== state },
        get canUndo() { return past.length > 0 },
        get canRedo() { return future.length > 0 },
        demo, blank, open,
        rename: name => change({...state, name: projectName(name)}),
        undo: () => travel(past, future),
        redo: () => travel(future, past),
        reset: () => change({...state, trial: state.original}),
        pin: () => change({...state, original: state.trial}),
        keep: doc => change({...state, trial: normalize(doc)}),
        edit: edits => change({...state, trial: lockedDocument(engine.edit(state.trial, edits))}),
        save(view, boundary) {
            if (!["trial", "original"].includes(view)) throw new Error("Choose a recording.")
            const run = view === "trial" ? trial : original
            run.at(boundary)
            return new TextEncoder().encode(JSON.stringify({framewake_studio: 1, ...state, view, boundary}))
        },
        markSaved() { saved = state }
    }
}
