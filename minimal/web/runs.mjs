function lampIsLit(mask, i) { return !!(BigInt(mask) & (1n << BigInt(i))) }

function litLamps(mask, count) {
    const lit = []
    for (let i = 0; i < count; i++) {
        if (lampIsLit(mask, i)) lit.push(i + 1)
    }
    return lit
}

// The two tapes belong to Blood. Scrubbing only paints those observations,
// so reviewing an older file never advances or replaces the live player.
function setupRuns(game, pause, refresh) {
    const panel = byId("recorder"), picker = byId("runFile")
    const range = byId("scrub"), at = byId("at"), jump = byId("jump")
    const live = byId("live"), error = byId("runError")
    const tick = n => `${n} tick${n === 1 ? "" : "s"}`
    const take = byId("take"), trial = byId("trial")
    const explain = byId("explain"), details = byId("details")
    const compare = byId("compareFile"), other = byId("otherFile"), pairLog = byId("pairLog")
    const edit = byId("editStep"), replacement = byId("replacement")
    const preview = byId("previewInput"), saveEdit = byId("saveEdit")
    const lanes = panel.querySelector(".lanes"), scope = panel.querySelector(".scope")
    let report, source, cursor = 0, request = 0, liveTick = 0
    let seekFailed = false, imported = ""

    const move = byId("moveLamp"), number = byId("lampNumber")
    const x = byId("lampX"), y = byId("lampY")
    const useCentre = byId("useCentre"), previewLamp = byId("previewLamp")
    x.max = game.width - 1
    y.max = game.height - 1
    let centres, recordedCentres
    function canCopy(i) {
        const point = recordedCentres?.[i], current = centres[i]
        return current && point && point.x >= 0 && point.x < game.width && point.y >= 0 && point.y < game.height &&
            (point.x !== current.x || point.y !== current.y)
    }
    function offerMove() {
        const current = centres[number.value]
        const valid = x.validity.valid && y.validity.valid
        const changed = valid && (x.valueAsNumber !== current.x || y.valueAsNumber !== current.y)
        previewLamp.disabled = !changed
        byId("moveHint").textContent = !valid ? `Whole pixels only. X 0–${x.max}, Y 0–${y.max}.` :
            !changed ? "Change a coordinate to try the same controls with one lantern moved." :
            `Move from (${current.x}, ${current.y}) and replay the original controls. Your flight stays intact.`
    }
    function fillCentre(point) {
        x.value = point.x
        y.value = point.y
        offerMove()
    }
    number.onchange = () => {
        useCentre.hidden = !canCopy(number.value)
        fillCentre(centres[number.value])
    }
    x.oninput = y.oninput = offerMove
    useCentre.onclick = () => {
        if (canCopy(number.value)) fillCentre(recordedCentres[number.value])
    }
    function setLamps({current, recorded}) {
        centres = current.lamps
        recordedCentres = recorded?.lamps
        number.replaceChildren()
        let first
        centres.forEach((point, i) => {
            if (!point) return
            number.add(new Option("Lantern " + (i + 1), i))
            if (first === undefined && canCopy(i)) first = i
        })
        move.hidden = !number.length
        if (move.hidden) return
        if (first !== undefined) number.value = first
        number.onchange()
    }
    previewLamp.onclick = () => {
        offerMove()
        if (previewLamp.disabled || move.disabled || move.hidden) return
        const i = Number(number.value), left = x.valueAsNumber, top = y.valueAsNumber
        try {
            const pair = game.openLampTrial(i, left, top)
            previewLamp.focus()
            showPair(pair, `Lantern ${i + 1} · (${left}, ${top})`, {
                lamp: true, save: () => download("lamp", "lantern-" + (i + 1))
            })
        } catch (e) { problem(e) }
    }

    function offerTrial() {
        // A click can follow a blur or a failed paint. Never accept a
        // different boundary from the one the player can actually see.
        let reason = ""
        if (!at.validity.valid) reason = "Enter a whole number from 0 to " + at.max + "."
        else if (seekFailed) reason = "Select a boundary to redraw the replay."
        else if (at.valueAsNumber !== cursor) reason = "Press Enter to preview this boundary."
        else if (!game.canTake(cursor)) reason = "Step back to a playable boundary."
        take.disabled = !!reason || !byId("runBusy").hidden
        compare.disabled = byId("comparison").hidden || !byId("runBusy").hidden
        explain.disabled = byId("comparison").hidden || !byId("runBusy").hidden ||
            details.hidden && (seekFailed || !at.validity.valid || at.valueAsNumber !== cursor)
        // The last step into a win can change even when play cannot continue.
        replacement.disabled = details.hidden || edit.hidden || !byId("runBusy").hidden ||
            seekFailed || !at.validity.valid || at.valueAsNumber !== cursor
        preview.disabled = replacement.disabled || !replacement.value
        byId("takeHint").textContent = reason || "Try the replay and keep your live flight."
    }

    function pending(busy, comparing = false) {
        byId("runBusy").hidden = !busy
        move.disabled = busy
        // Opening a modal blurs this field, committing even a partial edit.
        at.disabled = busy && comparing
        byId("saveOriginal").disabled = byId("saveReplay").disabled = busy
        offerTrial()
    }

    // Paint both sides offscreen before changing either visible canvas.
    // Reuse the previous canvases on the next scrub.
    const spare = {}
    function paint(side, pixels) {
        const canvas = spare[side] ??= byId(side).querySelector("canvas").cloneNode(false)
        if (canvas.width !== game.width) canvas.width = game.width
        if (canvas.height !== game.height) canvas.height = game.height
        const ctx = canvas.getContext("2d", {alpha: false})
        if (!ctx) throw Error("Cannot draw the recording.")
        ctx.putImageData(new ImageData(pixels, game.width, game.height), 0, 0)
        if (ctx.isContextLost?.()) {
            delete spare[side]
            throw Error("Cannot draw the recording.")
        }
    }
    function present(side, canvas) {
        spare[side].hidden = false
        canvas.replaceWith(spare[side])
        spare[side] = canvas
    }
    function prepare(i) {
        const pair = game.inspect(i)
        for (const side of ["original", "replay"]) {
            if (pair[side]) paint(side, game.recordingPixels(side, i))
        }
        return pair
    }
    const lights = state => {
        const lamps = litLamps(state.lit, game.lampCount)
        return lamps.length ? "Lit " + lamps.join(" · ") : "None lit"
    }
    const direction = input => ["left", "right", "up", "down"].filter(key => input[key]).join(" + ") || "still"
    function showSide(side, state, input) {
        const lane = byId(side)
        const canvas = lane.querySelector("canvas")
        const text = (key, value) => { lane.querySelector("." + key).textContent = value }
        if (!state) {
            canvas.hidden = true
            text("lamplight", "No replay here")
            text("position", "Ended at " + report.replay_end)
            text("direction", "Unpaired")
            return
        }
        present(side, canvas)
        text("lamplight", lights(state))
        text("position", `X ${state.x}   Y ${state.y}`)
        text("direction", input ? "Next · " + direction(input) : "End of run")
    }
    function showDetails(visible) {
        if (visible) {
            const e = game.explain(cursor)
            const point = p => `(${p.x},\u00a0${p.y})`
            const path = (a, b) => a ? point(a) + " → " + point(b) : point(b)
            byId("stepTitle").textContent = cursor ? `Step ${cursor - 1} → ${cursor}` : "Starting positions"
            byId("incoming").textContent = e.input ? "Input · " + direction(e.input) : "No input yet"
            byId("pastLabel").textContent = imported ? "Original" : "Live run"
            byId("pastPath").textContent = path(e.original_before, e.original)
            byId("pastLights").textContent = lights(e.original)
            byId("nowPath").textContent = e.replay ? path(e.replay_before, e.replay) : "Ended at " + report.replay_end
            byId("nowLights").textContent = e.replay ? lights(e.replay) : "Unpaired"
            const step = e.step, checks = byId("checks"), body = checks.tBodies[0]
            edit.hidden = !step
            replacement.value = ""
            if (step) {
                const {left, right, up, down} = e.input
                const original = left | (right << 1) | (up << 2) | (down << 3)
                for (const option of replacement.options) option.disabled = option.value === String(original)
                byId("editHint").textContent = `Change input ${cursor - 1} and replay the remaining controls.`
            }
            body.replaceChildren()
            checks.hidden = !step
            byId("motion").textContent = step ?
                `Requested ${point(step.requested)} · After bounds ${point(step.clamped)}` :
                cursor ? "No replay step at this boundary." : "Movement and lantern checks start on the first step."
            if (step) for (const check of step.lamps) {
                const row = body.insertRow()
                const lit = lampIsLit(e.replay.lit, check.id)
                row.classList.toggle("justLit", check.lit_this_step)
                row.insertCell().textContent = check.id + 1
                row.insertCell().textContent = point(check.centre)
                row.insertCell().textContent = check.distance_squared
                row.insertCell().textContent = check.threshold_squared
                row.insertCell().textContent = check.lit_this_step ? "Lit now" : lit ? "Lit" : "Dark"
                if (check.position) {
                    const cell = body.insertRow().insertCell()
                    cell.colSpan = 5
                    cell.textContent = "Checked from " + point(check.position)
                }
            }
        }
        details.hidden = byId("explainScope").hidden = !visible
        lanes.hidden = scope.hidden = visible
        explain.setAttribute("aria-expanded", visible)
        explain.textContent = visible ? "Show views" : "Step details"
    }
    function show(pair) {
        const i = cursor = pair.boundary
        seekFailed = false
        range.value = at.value = i
        byId("previous").disabled = i === 0
        byId("next").disabled = i === report.original_end
        showSide("original", pair.original, pair.input)
        showSide("replay", pair.replay, pair.replay_input)
        for (const name of ["lamplight", "position"]) {
            const differs = pair.replay && (name === "lamplight" ? pair.original.lit !== pair.replay.lit :
                pair.original.x !== pair.replay.x || pair.original.y !== pair.replay.y)
            for (const el of panel.querySelectorAll("." + name)) el.classList.toggle("changed", !!differs)
        }
        if (!details.hidden) updateDetails()
        offerTrial()
    }
    function updateDetails() {
        try { showDetails(true) }
        catch (e) {
            showDetails(false)
            problem(e)
        }
    }
    function seek(i) {
        try {
            const pair = prepare(i)
            error.hidden = true
            show(pair)
        } catch (e) {
            range.value = at.value = cursor
            seekFailed = true
            offerTrial()
            problem(e)
        }
    }
    // Prepare the report without replacing the pair. A failed import must
    // leave even an expanded settings table tied to the previous flight.
    function settings() {
        const {recorded, current, equal} = game.activeRules()
        const rows = document.createElement("tbody")
        const changes = []
        function row(label, saved, now) {
            const tr = rows.insertRow()
            const th = document.createElement("th")
            th.scope = "row"
            th.textContent = label
            tr.append(th)
            tr.insertCell().textContent = recorded ? saved : "—"
            tr.insertCell().textContent = now
            if (recorded && saved !== now) {
                tr.className = "different"
                changes.push(label)
            }
        }
        row("Speed", recorded?.speed, current.speed)
        row("Edge inset", recorded?.inset, current.inset)
        row("Light limit²", recorded?.threshold_squared, current.threshold_squared)
        const centre = p => p ? `(${p.x}, ${p.y})` : "Absent"
        current.lamps.forEach((p, i) => row("Lantern " + (i + 1), centre(recorded?.lamps[i]), centre(p)))
        const summary = equal === null ? "Not recorded" : equal ? "All match" :
            changes.length === 1 ? changes[0] + " differs" : changes.length + " differences"
        return {rows, summary, changed: equal === false, current, recorded}
    }

    function review(bytes, filename) {
        const candidate = game.open(bytes)
        let pair, rules
        try {
            rules = settings()
            pair = prepare(candidate.first ?? (candidate.unmatched_original ?
                candidate.compared_through + 1 : candidate.original_end))
        } catch (e) {
            // Blood accepted the file, but this browser could not display it.
            // Restore the pair used by inspect and export along with the view.
            if (source) {
                try { game.open(source) }
                catch {
                    byId("comparison").hidden = true
                    imported = ""
                    source = null
                }
            }
            throw e
        }
        source = bytes
        report = candidate
        const info = byId("ruleInfo")
        info.open = false
        setLamps(rules)
        info.querySelector("tbody").replaceWith(rules.rows)
        byId("ruleDelta").textContent = rules.summary
        byId("ruleDelta").classList.toggle("different", rules.changed)
        imported = filename || ""
        live.setAttribute("aria-pressed", !imported)
        byId("original").querySelector("h3").textContent = imported ? "Original" : "Live run"
        byId("saveOriginal").textContent = imported ? "Save original" : "Save live"
        const field = {x: "X position", y: "Y position", lit: "Lanterns"}[report.field]
        const extra = report.unmatched_original
        byId("verdict").textContent = report.count ? `${field} first differ${field === "Lanterns" ? "" : "s"} at ${report.first}` :
            report.equal ? "All observations match" : "Shared observations match"
        byId("interval").textContent = `Boundaries 0–${report.compared_through}` +
            (report.count ? ` · ${report.count} changed` : "") +
            (report.count > 1 ? ` · last at ${report.last}` : "") +
            (extra ? ` · ${extra} unpaired` : "")
        jump.hidden = report.equal
        jump.textContent = report.count ? "First change" : "First unpaired"
        range.max = at.max = byId("end").textContent = report.original_end
        range.disabled = report.original_end === 0
        byId("comparison").hidden = false
        showDetails(false)
        error.hidden = true
        show(pair)
    }

    function problem(e) {
        error.textContent = e.message
        error.hidden = false
    }
    function reviewLive() {
        ++request
        pending(false)
        try { review(game.save()) }
        catch (e) {
            // Never label the previous live run as the current one.
            if (!imported) byId("comparison").hidden = true
            offerTrial()
            problem(e)
        }
    }
    function differences(id, d, first, match, format) {
        const row = byId(id), examples = row.querySelector(".examples")
        row.querySelector("p").textContent = !d.count ? match :
            first + " at " + d.first + (d.count > 1 ? " · " + d.count + " changed · last at " + d.last : "")
        examples.hidden = !d.count
        if (d.count) {
            const [a, b] = examples.querySelectorAll("span")
            a.textContent = format(d.left)
            b.textContent = format(d.right)
        }
    }
    const pairReport = byId("pairReport"), pairViews = byId("pairViews")
    const pairAt = byId("pairAt"), pairScrub = byId("pairScrub")
    const pairStep = byId("pairStep"), pairProblem = byId("pairProblem")
    const findGap = byId("findGap"), gaps = byId("gapResults")
    let storedCursor, storedReport, storedMove
    function hideGaps() {
        gaps.hidden = true
        findGap.setAttribute("aria-expanded", false)
    }
    function gapRow(row, label, gap, from, end) {
        const [split, rejoin] = row.querySelectorAll("button")
        const note = row.lastElementChild
        split.hidden = !gap
        rejoin.hidden = !gap || gap.rejoin === null
        note.hidden = !rejoin.hidden
        if (!gap) {
            note.textContent = from === end ? "Match at " + end : "Match from " + from + " to " + end
            return
        }
        const span = gap.first === gap.last ? gap.first : gap.first + "–" + gap.last
        split.textContent = "Split " + span
        split.setAttribute("aria-label", "Split " + span + ". Go to " + gap.first + " where " + label + " differ.")
        split.onclick = () => go(gap.first)
        if (gap.rejoin === null) note.textContent = "No rejoin by " + end
        else {
            rejoin.textContent = (row.id === "gapPosition" ? "Meet" : "Match") + " at " + gap.rejoin
            rejoin.setAttribute("aria-label", rejoin.textContent + ". Compare " + label + ".")
            rejoin.onclick = () => go(gap.rejoin)
        }
        function go(i) {
            if (storedSeek(i)) findGap.focus()
        }
    }
    // Both searches can scan the full shared interval. Keep them off the scrub path.
    findGap.onclick = () => {
        if (!gaps.hidden) return hideGaps()
        try {
            const {position, state, from, common_through: end} = game.pairGap(storedCursor)
            const path = byId("gapPosition"), all = byId("gapState"), range = byId("gapRange")
            // A position difference always changes the saved state too.
            // Combine the rows only when both entire intervals coincide.
            const same = position && position.first === state.first && position.last === state.last
            path.hidden = !state
            all.hidden = !state || same
            range.hidden = !!same
            if (!state) {
                range.textContent = "Position and lights match " + (from === end ? "at " + end : "from " + from + " through " + end) + "."
            } else {
                range.textContent = "Current or next split · shared through " + end
                path.firstElementChild.textContent = same && position.rejoin !== null ?
                    "Lights match at rejoin" : "Position"
                gapRow(path, "positions", position, from, end)
                if (!same) gapRow(all, "positions and lights", state, from, end)
            }
            gaps.hidden = false
            pairProblem.hidden = true
            findGap.setAttribute("aria-expanded", true)
            gaps.scrollIntoView({block: "nearest"})
        } catch {
            pairProblem.textContent = "Cannot search the shared part of these flights."
            pairProblem.hidden = false
            pairProblem.scrollIntoView({block: "nearest"})
        }
    }
    function storedSide(side, entry, end, check) {
        const lane = byId(side)
        const canvas = lane.querySelector("canvas")
        if (entry) present(side, canvas)
        else canvas.hidden = true
        const text = (key, value) => { lane.querySelector("." + key).textContent = value }
        text("lamplight", entry ? lights(entry.state) : "Unpaired")
        text("position", entry ? `X ${entry.state.x}   Y ${entry.state.y}` : "Ended at " + end)
        text("direction", !entry ? "" : entry.input ? "In · " + direction(entry.input) : "Start")
        const detail = lane.querySelector(".lampCheck")
        detail.hidden = !check
        if (!check) return
        const point = p => `(${p.x}, ${p.y})`
        const lit = check.lit_before || check.lit_this_step
        detail.classList.toggle("lit", lit)
        const status = check.lit_before ? "Already lit" :
            check.lit_this_step ? "Lit now" : "Still dark"
        detail.querySelector("strong").textContent = status
        text("centre", "Lamp " + point(check.centre))
        const compare = check.distance_squared === check.threshold_squared ? "=" :
            check.distance_squared < check.threshold_squared ? "<" : ">"
        text("distance", `Distance² ${check.distance_squared} ${compare} ${check.threshold_squared}`)
        // A custom rule can move the spirit again after checking the lamp.
        const {x, y} = check.position
        text("checkedAt", x === entry.state.x && y === entry.state.y ? "" : "Checked from " + point(check.position))
        return `${status}. Squared distance ${check.distance_squared}, limit ${check.threshold_squared}.`
    }
    function storedSeek(i) {
        if (!storedReport || !pairLog.open) return false
        const end = Number(pairAt.max)
        try {
            const pair = game.pairAt(i)
            const evidence = storedMove ? game.lampEvidence(i) : null
            // Pixels are transient. Finish each copy before requesting the other.
            for (const side of ["left", "right"]) {
                if (pair[side]) paint(side, game.pairPixels(side, i))
            }
            const left = storedSide("left", pair.left, storedReport.left_end, evidence?.left)
            const right = storedSide("right", pair.right, storedReport.right_end, evidence?.right)
            const a = pair.left?.state, b = pair.right?.state
            const paired = a && b
            const highlight = (name, yes) => {
                for (const node of pairViews.querySelectorAll("." + name)) node.classList.toggle("changed", !!yes)
            }
            highlight("lamplight", paired && a.lit !== b.lit)
            highlight("position", paired && (a.x !== b.x || a.y !== b.y))
            highlight("direction", pair.input_equal === false)
            byId("pairStatus").textContent = !paired ? (a ? "A" : "B") + " only · no comparison" :
                (i === 0 ? "Start" : pair.input_equal ? "Same controls" : "Controls differ") +
                (pair.state_equal ? " · same observations" : " · observations differ")
            const start = "No lantern check before the first step."
            if (storedMove) byId("pairCaption").textContent = i === 0 ? start :
                `Each side shows the squared distance to lantern ${evidence.id + 1} and the limit in px².`
            byId("lampReading").textContent = !storedMove ? "" : i === 0 ? start :
                `Lantern ${evidence.id + 1}. A. ${left ?? "No step."} B. ${right ?? "No step."}`
            storedCursor = i
            hideGaps()
            findGap.disabled = !paired
            pairAt.value = pairScrub.value = i
            byId("pairPrevious").disabled = i === 0
            byId("pairNext").disabled = i === end
            pairProblem.hidden = true
            return true
        } catch {
            pairAt.value = pairScrub.value = storedCursor
            pairProblem.textContent = "Cannot draw the saved flights at this boundary."
            pairProblem.hidden = false
            pairProblem.scrollIntoView({block: "nearest"})
            return false
        }
    }
    function toggleStored(show) {
        pairReport.hidden = show
        pairViews.hidden = !show
        pairStep.textContent = show ? "Show summary" : "Step through"
        pairStep.setAttribute("aria-expanded", show)
        pairLog.setAttribute("aria-describedby", show ? "pairStatus" : "pairSummary")
        pairProblem.hidden = true
        pairLog.scrollTop = 0
        if (pairLog.open) (show ? pairScrub : byId("pairBack")).focus()
    }
    pairStep.onclick = () => {
        if (!pairViews.hidden) toggleStored(false)
        else if (storedSeek(storedCursor)) toggleStored(true)
    }
    pairScrub.oninput = () => storedSeek(pairScrub.valueAsNumber)
    pairAt.onchange = () => {
        if (pairAt.validity.valid) storedSeek(pairAt.valueAsNumber)
        else pairAt.value = storedCursor
    }
    pairAt.onkeydown = e => { if (e.key === "Enter") pairAt.blur() }
    byId("pairPrevious").onclick = () => storedSeek(storedCursor - 1)
    byId("pairNext").onclick = () => storedSeek(storedCursor + 1)
    pairLog.onclose = () => {
        // The close event may run after another comparison has opened.
        if (pairLog.open) return
        game.closePair()
        saveEdit.onclick = null
        storedReport = null
    }
    // Read two saved histories. The paused replay, scrubber and trial remain intact.
    function compareWith(bytes, label, editIndex) {
        // Both sides of a one-input experiment must use today's rules.
        const edited = editIndex !== undefined
        const d = game.openPair(edited ? game.save("replay") : source, bytes)
        showPair(d, label, edited ? {save: () => download(bytes, "input-" + editIndex)} : null)
    }
    function showPair(d, label, edit) {
        storedReport = d
        storedMove = !!edit?.lamp
        const end = Math.max(d.left_end, d.right_end)
        pairAt.max = pairScrub.max = byId("pairEnd").textContent = end
        const unpaired = end > d.common_through ? d.common_through + 1 : null
        const change = (id, first) => {
            const button = byId(id)
            button.hidden = first === null
            button.onclick = () => storedSeek(first)
        }
        change("toInput", d.input.first)
        change("toState", d.state.first)
        change("toTail", unpaired)
        findGap.hidden = !d.state.count
        hideGaps()
        storedCursor = Math.min(d.input.first ?? end, d.state.first ?? end, unpaired ?? end)
        toggleStored(false)
        byId("leftName").textContent = edit ? "Current replay" : imported || "Live flight"
        saveEdit.hidden = !edit
        saveEdit.textContent = edit?.lamp ? "Save move" : "Save edit"
        saveEdit.onclick = edit?.save ?? null
        if (!storedMove) byId("pairCaption").textContent = "Saved controls lead into this boundary. Both views use this pond."
        byId("pairScope").textContent = edit?.lamp ? "Both runs use the original controls. Only the lantern in B moved." :
            edit ? "Both flights use this pond. The original is unchanged." :
            "This compares the two recordings without replaying them."
        byId("rightName").textContent = label
        byId("leftEnd").textContent = tick(d.left_end)
        byId("rightEnd").textContent = tick(d.right_end)
        const through = d.common_through
        byId("pairSummary").textContent = d.equal ? (edit?.lamp ? "All observations match" : "Flights match") :
            d.input.count || d.state.count ? "Flights differ" : "Match over the shared interval"
        byId("pairRange").textContent = through ? "Shared boundaries 0–" + through : "Only boundary 0 is shared"
        differences("inputs", d.input, "First change", through ? "All shared inputs match" : "No shared inputs", direction)
        const field = {x: "X first differs", y: "Y first differs", lit: "Lanterns first differ"}[d.state.field]
        differences("observations", d.state, field, "All shared observations match",
            s => "(" + s.x + ", " + s.y + ") · " + lights(s))
        const tail = byId("pairTail"), extra = d.unmatched_left || d.unmatched_right
        tail.hidden = !extra
        if (extra) tail.textContent = (d.unmatched_left ? "A" : "B") + " only · " +
            (extra === 1 ? "boundary " + (through + 1) : extra + " unpaired boundaries, " + (through + 1) + "–" + (through + extra))
        error.hidden = true
        if (!trial.hidden) byId("compareTrial").focus()
        pairLog.showModal()
        pairLog.scrollTop = 0
    }
    replacement.onchange = offerTrial
    preview.onclick = () => {
        offerTrial()
        if (preview.disabled) return
        const index = cursor - 1
        try {
            const bytes = game.replaceInput(index, Number(replacement.value))
            const name = replacement.selectedOptions[0].textContent
            preview.focus()
            compareWith(bytes, `Input ${index} · ${name}`, index)
        } catch (e) { problem(e) }
    }
    byId("pairBack").onclick = () => pairLog.close()
    byId("compareTrial").onclick = () => {
        try { compareWith(game.save(), "Trial from " + cursor) }
        catch (e) { problem(e) }
    }
    function download(side, name = side) {
        try {
            const bytes = typeof side === "string" ? game.save(side) : side
            const link = document.createElement("a")
            link.download = `pond-${name}.mote`
            link.href = URL.createObjectURL(new Blob([bytes], {type: "application/octet-stream"}))
            link.click()
            setTimeout(() => URL.revokeObjectURL(link.href), 30000)
        } catch (e) {
            if (!pairLog.open) return problem(e)
            pairProblem.textContent = e.message
            pairProblem.hidden = false
        }
    }

    byId("runs").onclick = () => {
        ++request
        pause()
        const active = game.inTrial()
        const current = game.state()
        error.hidden = true
        // Returning from a trial must expose the two downloads again.
        showDetails(false)
        trial.hidden = !active
        byId("compareTrial").hidden = !active
        explain.hidden = active
        panel.classList.toggle("trying", active)
        panel.querySelector(".fileBar").hidden = active
        byId("runTitle").querySelector("span").textContent = active ? "Trial flight" : "Flight log"
        pending(false)
        if (active) {
            byId("comparison").hidden = true
            byId("liveLength").textContent = tick(liveTick)
            byId("trialFrom").textContent = "Trial from " + cursor
            byId("trialLength").textContent = tick(current.tick)
        } else {
            liveTick = current.tick
            live.textContent = "Live · " + tick(liveTick)
            if (imported) byId("comparison").hidden = false
            else reviewLive()
            offerTrial()
        }
        panel.showModal()
        panel.scrollTop = 0
    }
    byId("closeRuns").onclick = () => panel.close()
    explain.onclick = () => {
        if (details.hidden) updateDetails()
        else showDetails(false)
        offerTrial()
    }
    function switchFlight(action) {
        try { action() }
        catch (e) { problem(e); return }
        ++request
        panel.close()
        refresh()
    }
    take.onclick = () => {
        offerTrial()
        if (!take.disabled) switchFlight(() => game.takeControl(cursor))
    }
    byId("keepTrial").onclick = () => switchFlight(() => game.finishTrial(true))
    byId("discardTrial").onclick = () => switchFlight(() => game.finishTrial(false))
    byId("savePrevious").onclick = () => download("previous", "live")
    byId("saveTrial").onclick = () => download("live", "trial")
    live.onclick = reviewLive
    byId("openRun").onclick = () => picker.click()
    compare.onclick = () => other.click()
    picker.onchange = other.onchange = async event => {
        const input = event.target, file = input.files[0]
        input.value = ""
        if (!file) return
        const id = ++request, comparing = input === other
        error.hidden = true
        byId("runBusy").textContent = comparing ? "Comparing recordings…" : "Opening recording…"
        pending(true, comparing)
        let bytes
        try {
            if (!file.size || file.size > game.maxRecordingBytes) throw Error("Invalid .mote size.")
            bytes = new Uint8Array(await file.arrayBuffer())
        } catch (e) {
            if (panel.open && id === request) problem(e)
            return
        } finally {
            if (id === request) {
                pending(false)
                // Disabling Compare can drop focus. Leave deliberate navigation alone.
                if (comparing && panel.open && !panel.contains(document.activeElement)) compare.focus()
            }
        }
        if (!panel.open || id !== request) return
        try {
            if (comparing) compareWith(bytes, file.name || "Second recording")
            else review(bytes, file.name || "Opened recording")
        } catch (e) {
            problem(e)
        }
    }
    byId("saveOriginal").onclick = () => download("original", imported ? "original" : "live")
    byId("saveReplay").onclick = () => download("replay")
    byId("previous").onclick = () => seek(range.valueAsNumber - 1)
    byId("next").onclick = () => seek(range.valueAsNumber + 1)
    range.oninput = () => seek(range.valueAsNumber)
    jump.onclick = () => seek(report.first ?? report.compared_through + 1)
    at.oninput = offerTrial
    at.onchange = () => at.validity.valid ? seek(at.valueAsNumber) : offerTrial()
    at.onkeydown = e => { if (e.key === "Enter") at.blur() }
}
