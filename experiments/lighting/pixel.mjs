// The Pixel tab asks where one pixel comes from. Blood chooses each draw and
// explains the result. This file moves bytes and shows them. Nothing here runs,
// and no memory is reserved, before somebody asks for the first pixel.
const WIDE = 800, TALL = 450, AROUND = 8

export function pixelPanel({canvas, overlay, host}) {
    const ctx = overlay.getContext("2d")
    const at = {x:400, y:225}
    // `chosen` is a recorded object, and `found` is where it is at this tick.
    // `visited` is the tick of the last answer, and `edited` says that an edit took it.
    let result, shown = "trial", outline = false, active = false, before = false, edited = false, visited, chosen, found
    const make = (tag, text, name) => {
        const el = document.createElement(tag)
        if (text !== undefined) el.textContent = text
        if (name) el.className = name
        return el
    }
    const code = n => "#" + n.toString(16).padStart(6, "0")
    const metres = n => (n / 1000).toFixed(2) + " m"
    const fresh = () => result && result.tick === host.tick() && result.file === host.file() &&
        result.original === host.original() && result.record === host.record()
    const index = (x, y) => ((TALL - 1 - y) * WIDE + x) * 4

    function button(text, action, name) {
        const el = make("button", text, name)
        el.onclick = action
        return el
    }
    function swatch(n) {
        const el = make("span", undefined, "swatch")
        const box = make("i")
        box.style.background = code(n)
        el.append(box, make("code", code(n)))
        return el
    }

    // Draw over the game without touching it. The game's canvas stays as it is.
    function marks() {
        overlay.hidden = !active
        ctx.clearRect(0, 0, WIDE, TALL)
        if (!active) return
        if (fresh()) {
            const p = result.pictures
            // The object can have other triangles in the other picture, or none.
            const span = outline ? result.evidence.spans[shown === "original" ? 0 : 1] : undefined
            if (shown !== "trial" || outline) {
                const image = ctx.createImageData(WIDE, TALL), out = image.data
                for (let y = 0; y < TALL; y++) for (let x = 0; x < WIDE; x++) {
                    const i = index(x, y), o = (y * WIDE + x) * 4
                    if (shown === "original") {
                        out.set(p[0].subarray(i, i + 3), o)
                        out[o + 3] = 255
                    } else if (shown === "difference") {
                        const most = Math.max(...[0, 1, 2].map(k => Math.abs(p[0][i + k] - p[2][i + k])))
                        const grey = (p[2][i] + p[2][i + 1] + p[2][i + 2]) / 12
                        out[o] = most ? 255 : grey
                        out[o + 1] = most ? 150 - Math.min(most, 110) : grey
                        out[o + 2] = most ? 90 : grey
                        out[o + 3] = 255
                    }
                    if (span && edge(p[shown === "original" ? 1 : 3], span, x, y)) {
                        out[o] = 105; out[o + 1] = 255; out[o + 2] = 210; out[o + 3] = 255
                    }
                }
                ctx.putImageData(image, 0, 0)
            }
        }
        if (found?.corners.length) {
            // Two corners share an edge if one bit of their numbers differs.
            for (const [colour, width] of [["#10131d", 4], ["#ffd24a", 1.5]]) {
                ctx.strokeStyle = colour
                ctx.lineWidth = width
                ctx.beginPath()
                for (let k = 0; k < 8; k++) for (const bit of [1, 2, 4]) {
                    if (k & bit) continue
                    ctx.moveTo(found.corners[k].x, found.corners[k].y)
                    ctx.lineTo(found.corners[k | bit].x, found.corners[k | bit].y)
                }
                ctx.stroke()
            }
        }
        const x = at.x + .5, y = at.y + .5
        for (const [colour, width] of [["#10131d", 5], ["#ffffff", 2]]) {
            ctx.strokeStyle = colour
            ctx.lineWidth = width
            ctx.beginPath()
            ctx.arc(x, y, 11, 0, 7)
            for (const [a, b] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) {
                ctx.moveTo(x + 7 * a, y + 7 * b)
                ctx.lineTo(x + 19 * a, y + 19 * b)
            }
            ctx.stroke()
        }
    }
    const inside = (ids, span, x, y) => {
        if (x < 0 || y < 0 || x >= WIDE || y >= TALL) return false
        const i = index(x, y), n = ids[i] + 256 * ids[i + 1] + 65536 * ids[i + 2] - 1
        return n >= span.first && n < span.first + span.triangles
    }
    const edge = (ids, span, x, y) => inside(ids, span, x, y) && !(inside(ids, span, x - 1, y) && inside(ids, span, x + 1, y) &&
        inside(ids, span, x, y - 1) && inside(ids, span, x, y + 1))

    // Around the pixel of the answer. The cursor can be somewhere else by now.
    function magnify(picture, label) {
        const figure = make("figure"), view = make("canvas")
        view.width = view.height = 2 * AROUND + 1
        const c = view.getContext("2d"), image = c.createImageData(view.width, view.height)
        for (let y = 0; y < view.height; y++) for (let x = 0; x < view.width; x++) {
            const [a, b] = [result.x + x - AROUND, result.y + y - AROUND]
            if (a < 0 || b < 0 || a >= WIDE || b >= TALL) continue
            image.data.set(picture.subarray(index(a, b), index(a, b) + 4), (y * view.width + x) * 4)
        }
        c.putImageData(image, 0, 0)
        view.setAttribute("role", "img")
        view.setAttribute("aria-label", label + ": 17 by 17 pixels around " + result.x + ", " + result.y)
        figure.append(view, make("figcaption", label))
        return figure
    }

    function save() {
        const link = document.createElement("a")
        const {evidence, cost} = result
        link.href = URL.createObjectURL(new Blob([JSON.stringify({evidence, cost}, undefined, 1)], {type:"application/json"}))
        link.download = evidence.game.toLowerCase() + "-" + evidence.boundary + "-" + evidence.x + "-" + evidence.y + ".pixel.json"
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    }

    function inspect() {
        host.pause()
        const {x, y} = at
        try {
            const answer = host.inspect(x, y)
            result = {...answer, x, y, tick:host.tick(), file:host.file(), original:host.original(), record:host.record()}
            outline = false
            edited = false
            visited = result.tick
            host.status("")
        } catch (e) {
            result = undefined
            host.report(e.message)
        }
        show()
    }
    function move(x, y) {
        at.x = Math.max(0, Math.min(WIDE - 1, x))
        at.y = Math.max(0, Math.min(TALL - 1, y))
        for (const key of ["x", "y"]) {
            const el = document.getElementById("pixel-" + key)
            if (el) el.value = at[key]
        }
        marks()
    }

    // The settings that make this material or prop, if this editor has them.
    const settings = {"rig.deck":["Surfaces","rig.deck","colour"], "rig.paint":["Surfaces","rig.paint","colour"],
        "rig":["Finish","rig","sky"]}
    const jump = (text, place) => button(text, () => host.jump(...place), "link")
    const prop = (kind, id, key = "show") => kind === 100 ? ["Objects", id === 1 ? "left" : "right", key] : undefined

    function section(title, ...parts) {
        const el = make("section")
        el.append(make("h3", title), ...parts.filter(Boolean))
        return el
    }
    function facts(rows) {
        const list = make("dl")
        for (const [name, value] of rows) {
            const box = make("dd")
            box.append(...[value].flat().filter(v => v !== undefined))
            list.append(make("dt", name), box)
        }
        return list
    }

    // `shaded` says that the pixel has another colour without the key's shadow, and
    // `bent` that a normal map turns the surface there.
    function sight(name, s, shadows, shaded, bent) {
        const way = (s.facing <= 0 ? "The surface faces away from it" :
            Math.round(Math.acos(Math.min(1, s.facing / 1000)) * 180 / Math.PI) + "° from straight on") + (bent ? ", with its normal map" : "")
        const rows = [[name, [swatch(s.colour), make("span", s.power ? " " + metres(s.distance) + " away. " + way + "." : " Off.")]]]
        if (name !== "Key" || !s.power || s.facing <= 0) return rows
        if (s.beam < 1000) rows.push(["Beam", s.beam ? s.beam / 10 + "% of its strength here" : "Outside the cone"])
        const list = make("span")
        // The stored shadow has fewer samples than this line, so an edge near it counts.
        if (!s.between.length) list.append("Nothing on the line to the lamp." + (shaded ?
            " Without the key's shadow this pixel still has another colour. A shadow edge close by, bloom or edge smoothing can do that. The stored shadow was not recorded, so this tool cannot tell which." : ""))
        for (const b of s.between) {
            const place = prop(b.kind, b.id, "cast")
            const text = b.owner + (b.casts ? "" : ", which casts no shadow")
            list.append(place ? jump(text, place) : make("span", text), " ")
        }
        rows.push(["Between", list])
        if (!shadows) rows.push(["Shadow", "This quality or these settings draw none"])
        return rows
    }

    function place(entity) {
        const size = v => [v.x, v.y, v.z].map(n => (n / 36000).toFixed(3)).join(", "), m = entity.moved
        return [["Place", size(entity.lo) + " to " + size(entity.hi) + " m"],
            ["Moved", m.x || m.y || m.z ? size(m) + " m in that tick" : "Not in that tick"]]
    }
    // The recorded object that somebody chose. It stays chosen at other ticks, so
    // its way can be followed to the tick that gave it this motion.
    function selected() {
        const e = found.entity, box = make("div", undefined, "jumps")
        const go = (boundary, text) => button("Boundary " + boundary + ", " + text, () => { host.seek(boundary); focus("selected") }, "link")
        if (found.began && found.began < found.boundary) box.append(go(found.began, "where this motion began"))
        if (found.ends) box.append(go(found.ends, "where it changes"))
        if (visited !== undefined && visited !== found.boundary) box.append(go(visited, "where you inspected"))
        box.append(button("Clear selection", () => { chosen = undefined; show(); document.getElementById("inspect").focus() }, "link"))
        const el = section("Selected: " + e.owner, facts([["Boundary", found.boundary ? found.boundary + ", made by tick " + (found.boundary - 1) : "0, the start"], ...place(e)]), box)
        el.id = "selected"
        return el
    }

    function explain(e) {
        const both = ["original", "trial"], t = e.trial, front = t.layers[0]
        const out = []
        const apart = Math.max(...[16, 8, 0].map(n => Math.abs((e.original.colour >> n & 255) - (t.colour >> n & 255))))
        const pair = make("div", undefined, "pair")
        both.forEach((side, i) => {
            const box = make("div")
            box.append(magnify(result.pictures[2 * i], i ? "Trial" : "Original"), swatch(e[side].colour))
            pair.append(box)
        })
        const verdict = make("p", apart ? "Different by up to " + apart + " of 255." : "The same colour in both.",
            "verdict" + (apart ? " differs" : ""))
        const views = make("div", undefined, "views")
        views.setAttribute("role", "group")
        views.setAttribute("aria-label", "Picture to show")
        const quality = e.original.tier === t.tier ? (t.tier === t.asked && e.original.asked === t.asked ? "" : "Both in " + t.tier + ". ") :
            "Original in " + e.original.tier + ", trial in " + t.tier + ". "
        const refused = [["original", e.original], ["trial", t]].filter(([, s]) => s.asked !== s.tier).map(([side, s]) => "The " + side + " asks for " + s.asked + ", and this device could not install it.")
        for (const name of ["trial", "original", "difference"]) {
            const b = button(name[0].toUpperCase() + name.slice(1), () => { shown = name; show(name) })
            b.dataset.view = name
            b.setAttribute("aria-pressed", String(shown === name))
            views.append(b)
        }
        out.push(section("Pixel " + e.x + ", " + e.y, pair, verdict, ...(quality ? [make("p", quality + refused.join(" "), "tiers")] : []), views))

        const c = e.change, change = []
        if (!c.pixels) change.push(make("p", "No pixel of the frame is different."))
        else {
            change.push(facts([
                ["Whole frame", c.pixels.toLocaleString("en") + " of 360,000 pixels, by up to " + c.most],
                [front.owner, c.owner.changed + " of " + c.owner.pixels + " pixels near this one"],
                ["Others", c.others.pixels ? c.others.changed + " of " + c.others.pixels + " pixels near this one" : "None near this one"]
            ]))
            const list = make("ul")
            for (const o of c.owners.sort((a, b) => b.changed - a.changed).slice(0, 5))
                list.append(make("li", o.owner + " · " + o.changed.toLocaleString("en") + " of " + o.pixels.toLocaleString("en")))
            change.push(list)
        }
        out.push(section("Changed by the trial", ...change))

        const jumps = make("div", undefined, "jumps")
        jumps.append(button(outline ? "Hide outline" : "Outline " + front.owner, () => {
            outline = !outline
            show("outline")
        }, "link"))
        if (e.entity) jumps.append(button("Select " + front.owner, () => {
            chosen = {kind:e.entity.kind, id:e.entity.id}
            show("selected")
        }, "link"))
        if (prop(front.kind, front.id)) jumps.append(jump("Edit " + front.owner, prop(front.kind, front.id)))
        if (settings[t.coat.section]) jumps.append(jump("Edit " + t.coat.name.toLowerCase(), settings[t.coat.section]))
        const rows = [["Drawn by", front.owner + ", triangle " + (front.triangle + 1) + " of " + front.triangles +
            ". Number " + (front.order + 1).toLocaleString("en") + " in the lighting draw."]]
        if (front.distance >= 0) rows.push(["Distance", metres(front.distance)])
        rows.push(["Tick", e.maker ? "Tick " + e.maker.tick + " made boundary " + e.boundary + ". Held: " + e.maker.input
            : "Boundary 0 is the start. No tick made it."])
        if (e.entity) {
            rows.push(...place(e.entity))
        } else rows.push(["Place", front.kind === 100 ? "A prop of this editor. The recording does not have it." : "Scenery. The recording does not have it."])
        out.push(section("Object", facts(rows), jumps))

        const stack = make("ol", undefined, "stack")
        for (const l of t.layers) {
            const li = make("li")
            const why = {Front:"in front", Covered:"drawn first, then covered", Hidden:"behind, so not drawn"}[l.state]
            li.append(make("b", l.owner), make("span", l.material + " · " + (l.distance < 0 ? "" : metres(l.distance) + " · ") + why))
            stack.append(li)
        }
        if (t.more) stack.append(make("li", "There are more objects behind these."))
        out.push(section("All objects at this pixel", stack))

        const m = t.coat, old = e.original.coat
        const coat = [["Material", [make("span", m.name + " "), swatch(m.colour)]]]
        if (front.material !== "Sky") {
            coat.push(["Finish", "Metallic " + m.metal + "%, roughness " + m.rough + "%, emission " + m.emission + "%"])
            coat.push(["Normal map", t.texel ? [m.normal + " at " + m.strength + "%. Texel " + t.texel.x + ", " + t.texel.y + " ", swatch(t.texel.value)] : m.normal === "None" || m.normal === "Smooth" ? "None" : m.normal + " at 0%, so it is not read"])
        }
        if (old && JSON.stringify(old) !== JSON.stringify(m))
            coat.push(["Original", [make("span", old.name + " "), swatch(old.colour), make("span", " metallic " + old.metal + "%, roughness " + old.rough + "%, emission " + old.emission + "%, " + old.normal)]])
        out.push(section("Material and texture", facts(coat)))

        const rig = JSON.parse(result.file).rig
        if (t.key) out.push(section("Lamps", facts([...sight("Key", t.key, rig.shadows && t.tier !== "Direct",
            t.without.some(w => w.input === "Key shadow" && w.colour !== t.colour), !!t.texel), ...sight("Fill", t.fill, true, false, !!t.texel)])))

        const table = make("table")
        const head = make("tr")
        head.append(...["Without", "Original", "Trial"].map(text => { const th = make("th", text); th.scope = "col"; return th }))
        table.append(head)
        for (const name of new Set(both.flatMap(side => e[side].without.map(w => w.input)))) {
            const row = make("tr"), th = make("th", name)
            th.scope = "row"
            row.append(th)
            for (const side of both) {
                const w = e[side].without.find(item => item.input === name), td = make("td")
                td.append(!w ? "Not used" : w.colour === e[side].colour ? "No change" : swatch(w.colour))
                row.append(td)
            }
            table.append(row)
        }
        out.push(section("The same pixel without one input", table))

        const steps = look => {
            const passes = make("ol", undefined, "steps")
            for (const p of look.passes) passes.append(make("li", p.name + " · " + (p.corners ? p.corners.toLocaleString("en") + " corners" : "off")))
            return passes
        }
        out.push(section("Draw calls of the trial", steps(t)))
        if (JSON.stringify(e.original.passes) !== JSON.stringify(t.passes)) out.push(section("Draw calls of the original", steps(e.original)))

        const known = make("dl")
        for (const s of e.sources) known.append(make("dt", s.source === "Unavailable" ? "Not recorded" : s.source), make("dd", s.what))
        const ms = n => n.toFixed(1) + " ms"
        const cost = result.cost
        out.push(section("How this is known", known, make("p", "Four pictures took " + ms(cost.draw) + " to draw and " + ms(cost.read) +
            " to read back. " + cost.steps + " more draws for this pixel took " + ms(cost.step) + ".", "cost"),
            button("Save this answer", save, "link")))
        return out
    }

    function focus(name) {
        const root = host.root
        if (name === "outline") [...root.querySelectorAll(".link")].find(b => /utline/.test(b.textContent))?.focus()
        else if (name === "selected") root.querySelector("#selected .link")?.focus()
        else root.querySelector("[data-view=" + name + "]")?.focus()
    }
    // Keep the place of the reader. `name` is the control to keep.
    function show(name) {
        if (!active) return
        found = chosen && !host.lost() ? host.select(chosen.kind, chosen.id) : undefined
        const root = host.root
        const top = make("section"), now = fresh()
        const row = make("div", undefined, "pick")
        for (const key of ["x", "y"]) {
            const label = make("label", key.toUpperCase()), input = make("input")
            Object.assign(input, {type:"number", id:"pixel-" + key, min:0, max:key === "x" ? WIDE - 1 : TALL - 1, value:at[key]})
            input.onchange = () => move(key === "x" ? Math.round(Number(input.value)) : at.x, key === "y" ? Math.round(Number(input.value)) : at.y)
            label.append(input)
            row.append(label)
        }
        const go = button((result || before) && !now ? "Inspect again" : "Inspect pixel", inspect, "primary")
        go.id = "inspect"
        row.append(go)
        const text = edited ? "An edit cleared the last answer." : result && !now ? "These are not the settings or the tick of the last result." :
            result ? undefined : "Choose a pixel in the picture, or use the arrow keys on it and press Enter. This tick is drawn again to find out. The recording stays as it is."
        top.append(row)
        if (text) top.append(make("p", text))
        const keep = make("div", undefined, "jumps")
        const kept = host.original() !== host.first()
        if (host.file() !== host.original()) keep.append(button("Compare later edits with these settings", () => { host.keep(host.file()); show() }, "link"))
        if (kept) keep.append(button("Compare with the first settings", () => { host.keep(host.first()); show() }, "link"))
        top.append(make("p", "Original: " + (kept ? "the settings that you kept." : "the first settings of this game.")), keep)
        root.replaceChildren(top, ...found ? [selected()] : [], ...now ? explain(result.evidence) : [])
        root.classList.add("pixel")
        if (name) focus(name)
        marks()
    }

    // The canvas keeps its shape, so a low window leaves room at its sides.
    function spot(event) {
        const box = canvas.getBoundingClientRect(), scale = Math.min(box.width / WIDE, box.height / TALL)
        return [Math.floor((event.clientX - box.x - (box.width - WIDE * scale) / 2) / scale),
                Math.floor((event.clientY - box.y - (box.height - TALL * scale) / 2) / scale)]
    }
    canvas.addEventListener("click", event => {
        if (!active || host.lost()) return
        const [x, y] = spot(event)
        if (x < 0 || y < 0 || x >= WIDE || y >= TALL) return
        move(x, y)
        inspect()
    })
    canvas.addEventListener("keydown", event => {
        if (!active || event.altKey || event.ctrlKey || event.metaKey) return
        const step = event.shiftKey ? 10 : 1
        const way = {ArrowLeft:[-1, 0], ArrowRight:[1, 0], ArrowUp:[0, -1], ArrowDown:[0, 1]}[event.key]
        if (way) move(at.x + way[0] * step, at.y + way[1] * step)
        else if (event.key === "Enter") inspect()
        else return
        event.preventDefault()
        event.stopPropagation()
    })
    return {
        open() {
            active = true
            canvas.tabIndex = 0
            canvas.classList.add("picking")
            show()
        },
        close() {
            if (!active) return
            active = false
            // The pictures are 5.5 MB. Blood frees its own copies with this tab.
            before ||= !!result
            result = visited = undefined
            edited = outline = false
            shown = "trial"
            canvas.removeAttribute("tabindex")
            canvas.classList.remove("picking")
            host.root.classList.remove("pixel")
            marks()
        },
        // An edit takes the answer for good. The same settings can come back in another
        // quality, if the device cannot install the one that it had.
        edited() {
            if (result) {
                result = undefined
                before = edited = true
                outline = false
            }
            // Also if no frame follows.
            if (active) show()
        },
        // The frame or its settings changed. Old marks would be wrong now.
        stale() { if (active) show() },
        forget() { result = visited = undefined; before = edited = outline = false; chosen = undefined; shown = "trial"; if (active) show() }
    }
}
