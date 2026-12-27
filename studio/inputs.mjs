function setupInputs(editor) {
    const {player} = editor
    const chooser = el("logTick")
    let index = 0
    function go(i) {
        const run = player.run
        const selected = clamp(Math.trunc(i) || 0, 0, Math.max(run.doc.inputs.length - 1, 0))
        editor.seek(Math.min(selected, run.end))
        // Seeking follows the playhead. The log can also select unused input.
        index = selected
        render(false)
    }
    function jump(direction) {
        const inputs = player.run.doc.inputs
        for (let i = index + direction; i >= 0 && i < inputs.length; i += direction) {
            if (inputs[i] & 4) return i
        }
        return -1
    }
    function render(follow = true) {
        const {run, tick} = player, inputs = run.doc.inputs
        if (follow) index = Math.min(tick, Math.max(0, inputs.length - 1))
        const first = Math.max(0, Math.min(index - 3, inputs.length - 7))
        const buttons = el("buttons")
        buttons.replaceChildren()
        chooser.max = Math.max(0, inputs.length - 1)
        chooser.value = index
        chooser.disabled = !inputs.length
        el("inputCount").textContent = inputs.length + " ticks"
        for (let i = first; i < Math.min(first + 7, inputs.length); i++) {
            const row = make("div"), number = make("button", i)
            number.className = "jumpTo"
            number.title = i < run.end ? "Go to tick " + i : "Not played"
            number.onclick = () => go(i)
            row.className = "inputRow" + (i === index ? " active" : "")
            row.append(number)
            for (const [bit, label] of ["←", "→", "Jump"].entries()) {
                const toggle = make("button", label), mask = 1 << bit
                toggle.disabled = !editor.editable
                toggle.setAttribute("aria-pressed", !!(inputs[i] & mask))
                toggle.setAttribute("aria-label", ["Left", "Right", "Jump"][bit] + " at tick " + i)
                toggle.onclick = () => {
                    if (editor.edit([[8, i, inputs[i] ^ mask]], i)) go(i)
                }
                row.append(toggle)
            }
            buttons.append(row)
        }
        el("prevJump").disabled = jump(-1) < 0
        el("nextJump").disabled = jump(1) < 0
        el("append").disabled = !editor.editable || inputs.length >= LIMIT
        el("trim").disabled = !editor.editable || index >= inputs.length
        el("trim").title = "Keep inputs before tick " + index
        el("logHint").textContent = !editor.editable ? "Select Trial to change the log." :
            index >= run.end && inputs.length ? "This input is after the run ended. It stays in the recording." :
            "Each row drives one tick. Select a button to change it. Trim removes this tick and all later inputs."
    }
    chooser.onchange = () => go(clamp(chooser.valueAsNumber || 0, 0, +chooser.max))
    chooser.onkeydown = event => { if (event.key === "Enter") chooser.blur() }
    on("prevJump", () => go(jump(-1)))
    on("nextJump", () => go(jump(1)))
    on("append", () => {
        const i = player.run.doc.inputs.length
        if (editor.edit([[8, i, 0]], i)) go(i)
    })
    on("trim", () => editor.edit([[9, index]], index))
    return {render}
}
