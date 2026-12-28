// Build the fields once. Replaying a trial must not replace a focused control.
function ruleControls(change) {
    const fields = [
        ["speed", "Run speed", "px/tick", 1, 16],
        ["gravity", "Gravity", "px/tick²", 1, 16],
        ["jump_speed", "Jump speed", "px/tick", 1, 32],
        ["grace", "Jump grace", "ticks", 0, 120],
        ["buffer", "Jump buffer", "ticks", 0, 120]
    ].map(([key, title, unit, min, max]) => {
        const row = document.createElement("div"), label = document.createElement("label")
        const small = document.createElement("small"), input = document.createElement("input")
        input.id = label.htmlFor = "rule-" + key
        input.type = "number"
        input.inputMode = "numeric"
        input.min = min
        input.max = max
        input.step = 1
        label.textContent = title
        small.id = input.id + "-unit"
        small.textContent = unit
        input.setAttribute("aria-describedby", small.id)
        function commit(n) {
            if (!Number.isInteger(n) || n < min || n > max) {
                $("rulesNote").textContent = title + " needs a whole number from " + min + " to " + max + "."
                input.value = input.defaultValue
                return
            }
            change(key, n)
        }
        input.onchange = () => commit(input.valueAsNumber)
        input.onkeydown = event => {
            if (event.key === "Escape") input.value = input.defaultValue
            if (["Enter", "Escape"].includes(event.key) && !event.isComposing) {
                event.preventDefault()
                input.blur()
            }
        }
        function button(delta) {
            const b = document.createElement("button")
            b.textContent = delta > 0 ? "+" : "−"
            b.setAttribute("aria-label", (delta > 0 ? "Increase " : "Decrease ") + title.toLowerCase())
            b.onclick = () => commit(input.valueAsNumber + delta)
            return b
        }
        const minus = button(-1), plus = button(1)
        row.append(label, small, minus, input, plus)
        $("ruleFields").append(row)
        return {key, row, input, minus, plus, min, max}
    })
    return (rules, original, editable, previous) => {
        let changed = false
        for (const {key, row, input, minus, plus, min, max} of fields) {
            const value = rules[key], different = value !== original[key]
            changed ||= different
            row.classList.toggle("changed", different)
            // A window blur pauses the game but need not commit the focused
            // input. Keep that draft until the field itself loses focus.
            if (document.activeElement !== input || !editable || input.defaultValue !== String(value)) {
                input.defaultValue = value
                input.value = value
            }
            input.disabled = !editable
            minus.disabled = !editable || value <= min
            plus.disabled = !editable || value >= max
        }
        $("previousRules").disabled = !editable || !previous
        $("resetRules").disabled = !editable || !changed
        $("rulesNote").textContent = editable ? "Changes replay the same buttons from spawn." :
            "Pause on Trial to change movement."
    }
}
