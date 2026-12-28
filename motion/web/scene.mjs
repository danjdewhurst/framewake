// This view draws only the archived collision geometry. A recording has no
// sprite atlas. Positions are the top left of the controller in world units.
const laneColor = ["#cdbbff", "#71edca"]

function surface(canvas) {
    const {width, height} = canvas.getBoundingClientRect()
    const d = Math.min(3, window.devicePixelRatio || 1)
    const w = Math.max(1, Math.round(width * d))
    const h = Math.max(1, Math.round(height * d))
    if (w !== canvas.width || h !== canvas.height) {
        canvas.width = w
        canvas.height = h
    }
    const c = canvas.getContext("2d")
    c.setTransform(d, 0, 0, d, 0, 0)
    c.clearRect(0, 0, width, height)
    return {c, width, height}
}

// Limit work to visible cells and a short stretch of each recorded path.
// Subtract the camera in world units before scaling near i32 extremes.
function drawScene(canvas, runs, selected, at) {
    const {c, width: w, height: h} = surface(canvas)
    const active = runs[selected], terrain = active.terrain
    const {cell, origin, columns, rows} = terrain
    const pose = active.poses[Math.min(active.ticks, at)]
    const {x, y} = pose.position
    const unit = Math.max(active.size.x, active.size.y)
    const extent = Math.max(unit, Math.min(unit * 3, Math.max(cell.x, cell.y)))
    const scale = Math.min(w / (extent * 11), h / (extent * 5.2))
    const center = (pos, offset, count, step, body) => {
        const span = count * step
        const middle = offset + span / 2
        const focus = pos + body / 2
        const distance = Math.max(-extent, Math.min(extent, middle - focus))
        return focus + distance
    }
    const cx = center(x, origin.x, columns, cell.x, active.size.x)
    const cy = center(y, origin.y, rows, cell.y, active.size.y)
    const left = cx - w / (2 * scale), top = cy - h / (2 * scale)
    const X = value => (value - left) * scale
    const Y = value => (value - top) * scale

    const sky = c.createLinearGradient(0, 0, 0, h)
    sky.addColorStop(0, "#111b32")
    sky.addColorStop(.7, "#203857")
    sky.addColorStop(1, "#243550")
    c.fillStyle = sky
    c.fillRect(0, 0, w, h)
    // A world-space grid stays readable when a cell is a fraction of a pixel.
    const interval = Math.pow(2, Math.round(Math.log2(32 / scale)))
    c.beginPath()
    for (let i = 0, n = Math.ceil(left / interval); i <= w / (interval * scale); i++) {
        const px = Math.round(X((n + i) * interval)) + .5
        c.moveTo(px, 0)
        c.lineTo(px, h)
    }
    for (let i = 0, n = Math.ceil(top / interval); i <= h / (interval * scale); i++) {
        const py = Math.round(Y((n + i) * interval)) + .5
        c.moveTo(0, py)
        c.lineTo(w, py)
    }
    c.strokeStyle = "#aac9ff15"
    c.lineWidth = 1
    c.stroke()
    const x0 = Math.max(0, Math.floor((left - origin.x) / cell.x))
    const y0 = Math.max(0, Math.floor((top - origin.y) / cell.y))
    const x1 = Math.min(columns, Math.ceil((left + w / scale - origin.x) / cell.x))
    const y1 = Math.min(rows, Math.ceil((top + h / scale - origin.y) / cell.y))
    const tile = (i, j) => j < 0 ? 0 : active.bytes[52 + 36 + 3 * (j * columns + i) + 2]
    for (let j = y0; j < y1; j++) {
        for (let i = x0; i < x1; i++) {
            const type = tile(i, j)
            if (type === 0) continue
            const x = X(origin.x + i * cell.x), y = Y(origin.y + j * cell.y)
            const dx = cell.x * scale, dy = cell.y * scale
            const x2 = Math.min(w + 1, x + dx), y2 = Math.min(h + 1, y + dy)
            if (type === 2) {
                c.fillStyle = "#76ddff"
                c.fillRect(Math.max(x, 0), y, Math.min(dx, x2), Math.min(4, dy))
                c.fillStyle = "#70dcff55"
                c.fillRect(Math.max(x, 0), y + 4, Math.min(dx, x2), Math.min(7, dy / 3))
                continue
            }
            c.fillStyle = (i + j) % 2 ? "#304667" : "#354e73"
            c.fillRect(Math.max(x, 0), Math.max(y, 0), Math.min(dx, x2), Math.min(dy, y2))
            if (dx > 10 && dy > 10) {
                c.fillStyle = "#17283e80"
                c.fillRect(x, Math.max(y, 0), 2, Math.min(dy, y2))
                c.fillRect(Math.max(x, 0), y2 - 2, Math.min(dx, x2), 2)
                c.fillStyle = "#b7d5fc30"
                c.fillRect(x + 6, y + 8, 3, 3)
            }
            if (tile(i, j - 1) !== 1) {
                c.fillStyle = "#f2a773"
                c.fillRect(Math.max(x, 0), y, Math.min(dx, x2), Math.min(5, dy))
                c.fillStyle = "#ffda9b"
                c.fillRect(Math.max(x, 0), y, Math.min(dx, x2), Math.min(2, dy))
            }
        }
    }

    const colors = laneColor
    const order = [1 - selected, selected]
    for (const index of order) {
        const run = runs[index]
        if (!run?.poses[at]) continue
        const from = Math.max(0, at - 24), to = Math.min(run.ticks, at + 24)
        const point = p => [X(p.position.x + run.size.x / 2), Y(p.position.y + run.size.y / 2)]
        const points = run.poses.slice(from, to + 1).map(point)
        c.save()
        c.lineJoin = "round"
        c.lineCap = "round"
        c.lineWidth = index === selected ? 2.5 : 2
        c.strokeStyle = colors[index]
        c.fillStyle = colors[index]
        for (let i = 1; i < points.length; i++) {
            const [u, v] = points[i - 1], [px, py] = points[i]
            // The controller sweeps X before Y. A straight diagonal can cross a solid corner.
            c.globalAlpha = from + i <= at ? .84 : .48
            c.beginPath()
            c.moveTo(u, v)
            c.lineTo(px, v)
            c.lineTo(px, py)
            c.stroke()
        }
        for (const [i, [u, v]] of points.entries()) {
            c.globalAlpha = from + i <= at ? .95 : .72
            c.beginPath()
            c.arc(u, v, Math.min(3.4, Math.max(2, scale * .35)), 0, Math.PI * 2)
            c.fill()
        }
        c.restore()
    }
    for (const index of order) {
        const run = runs[index], p = run?.poses[at]
        if (!p) continue
        const x = X(p.position.x), y = Y(p.position.y)
        const dx = run.size.x * scale, dy = run.size.y * scale
        c.save()
        c.strokeStyle = colors[index]
        c.lineWidth = index === selected ? 2 : 1.5
        c.fillStyle = index === selected ? colors[index] : colors[index] + "44"
        c.fillRect(x, y, dx, dy)
        c.strokeRect(x, y, dx, dy)
        if (dx >= 13 && dy >= 15 && index === selected) {
            c.fillStyle = "#112036"
            c.fillRect(x + dx * .14, y + dy * .21, dx * .72, dy * .26)
            c.fillStyle = "#ecfbff"
            c.fillRect(x + dx * .49, y + dy * .25, dx * .23, dy * .08)
            c.fillStyle = "#19264066"
            c.fillRect(x, y + dy * .84, dx, dy * .16)
        }
        if (index === selected) {
            const mid = x + dx / 2
            c.fillStyle = colors[index]
            c.beginPath()
            c.moveTo(mid - 5, y - 13)
            c.lineTo(mid + 5, y - 13)
            c.lineTo(mid, y - 7)
            c.fill()
        }
        c.restore()
    }
    c.font = "600 12px system-ui"
    c.fillStyle = "#c7d8ef"
    c.textAlign = "left"
    const coords = "X " + x + "    Y " + y
    const yScale = c.measureText(coords).width + 160 > w ? 42 : 17
    c.fillText(coords, 15, 23)
    const span = interval * scale
    c.fillStyle = "#a0b8d6"
    c.fillRect(w - span - 15, yScale, span, 1)
    for (const dx of [0, span]) c.fillRect(w - 15 - dx, yScale - 3, 1, 7)
    c.textAlign = "right"
    c.fillText(interval + " px", w - 23 - span, yScale + 5)
    canvas.setAttribute("aria-label", "Runner " + (selected ? "B" : "A") +
        " at (" + x + ", " + y + ") on " + columns + " by " + rows + " terrain.")
}

function drawMarks(canvas, run, last, changes) {
    const {c, width: w, height: h} = surface(canvas)
    const position = n => Math.round((w - 2) * n / Math.max(1, last))
    c.fillStyle = "#ffbd83"
    for (const n of changes) c.fillRect(position(n), 6, 2, h - 6)
    c.fillStyle = "#cdbbff"
    for (const p of run.poses)
        if (p.next?.input.jump) c.fillRect(position(p.boundary), 0, 3, 5)
}
