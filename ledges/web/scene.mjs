// Six source pixels per world pixel. Draw the two lanes at the same scale.
// Only the report determines position and contacts, including in close-up.
const unit = 6
const horizon = 137
const top = 60
const ink = "#20233e"

function rect(c, color, x, y, w, h) {
    c.fillStyle = color
    c.fillRect(x, y, w, h)
}

function gradient(c, start, end, colors) {
    const paint = c.createLinearGradient(0, start, 0, end)
    colors.forEach((color, i) => paint.addColorStop(i / (colors.length - 1), color))
    return paint
}

// Build the distant shore once. Its small details are fixed across scrubs.
function shoreline() {
    const image = document.createElement("canvas")
    image.width = 480
    image.height = 210
    const c = image.getContext("2d")
    rect(c, gradient(c, 0, horizon, ["#445390", "#a57db1", "#f79f89", "#ffcc8a"]), 0, 0, 480, horizon)
    const glow = c.createRadialGradient(305, 86, 16, 305, 86, 92)
    glow.addColorStop(0, "#ffe89088")
    glow.addColorStop(1, "#ffcd7500")
    rect(c, glow, 210, 0, 192, 140)
    for (let y = -26; y <= 26; y += 2) {
        const r = Math.round(Math.sqrt(27 * 27 - y * y))
        rect(c, y < 10 ? "#fff2bd" : "#ffeaaa", 305 - r, 86 + y, r * 2, 2)
    }
    for (const [x, y, w] of [[-13, 27, 65], [42, 39, 42], [128, 24, 31], [205, 57, 66],
            [328, 42, 60], [390, 27, 105], [255, 91, 52], [32, 85, 55], [440, 71, 41]]) {
        rect(c, "#ffc5aa66", x, y, w, 4)
        rect(c, "#ffc5aa55", x + 13, y - 5, Math.floor(w * .5), 5)
        rect(c, "#ffdcaf66", x - 8, y + 4, w + 26, 2)
    }
    for (const [x, y] of [[167, 42], [182, 35], [202, 38], [360, 71], [371, 65]]) {
        rect(c, ink, x, y, 3, 1)
        rect(c, ink, x + 3, y + 1, 2, 1)
        rect(c, ink, x + 5, y, 3, 1)
    }
    for (const [base, color, phase] of [[104, "#a26786", 1], [118, "#755a84", 4], [132, "#49476e", 0]]) {
        for (let x = 0; x < 480; x += 3) {
            const y = base + Math.round(6 * Math.sin(x / 14 + phase) + 4 * Math.sin(x / 8) -
                Math.max(0, Math.abs(x - 245) - 90) / 7)
            if (y < horizon) rect(c, color, x, y, 3, horizon - y)
        }
    }
    // Lighthouse and cottages on the far headland.
    for (const [x, y, w] of [[355, 111, 21], [402, 101, 22], [430, 108, 13], [86, 106, 18]]) {
        rect(c, "#483963", x, y, w, 135 - y)
        for (let i = 0; i < 5; i++) rect(c, "#463452", x + 2*i - 1, y - 2*i, w + 2 - 4*i, 2)
        rect(c, "#ffbc79", x + 4, y + 5, 3, 5)
    }
    const x = 388
    rect(c, "#594065", x - 7, 65, 14, 55)
    rect(c, "#ffe0af", x - 6, 65, 8, 47)
    rect(c, "#d85d60", x - 6, 74, 8, 10)
    rect(c, "#d85d60", x - 6, 95, 8, 10)
    rect(c, ink, x - 11, 61, 22, 5)
    rect(c, ink, x - 7, 48, 14, 13)
    rect(c, "#fff4a6", x - 5, 50, 10, 9)
    rect(c, "#46334c", x - 1, 50, 2, 9)
    for (let i = 0; i < 5; i++) rect(c, "#302c53", x - 10 + i*2, 46 - 2*i, 20 - 4*i, 2)
    rect(c, "#302c53", x - 1, 29, 2, 13)
    rect(c, "#ff8a64", x + 1, 29, 10, 4)
    rect(c, gradient(c, horizon, 210, ["#ef9389", "#756a98", "#344975", "#223259"]), 0, horizon, 480, 73)
    for (let i = 0; i < 160; i++) {
        const at = (73*i + i*i) % 467
        const y = horizon + (29*i % 68)
        rect(c, Math.abs(at - 305) < 36 ? "#ffe196" : "#fba0aa88", at, y, 2 + i % 19, 1 + i % 2)
    }
    return image
}

function pier(c, box) {
    const x = unit * box.x, y = top + unit * box.y
    const w = unit * box.width, h = unit * box.height
    rect(c, ink, x, y, w, h)
    for (let row = 0; row < 3; row++) {
        for (let i = 0; i < w - 4; i += 24) {
            const color = ["#394466", "#303656", "#443d5c"][(row + i / 24) % 3]
            rect(c, color, x + i + 2, y + 13 + row * 12, 21, 10)
            rect(c, "#5e5770", x + i + 3, y + 13 + row * 12, 12, 2)
        }
    }
    rect(c, "#985058", x, y + 1, w, 7)
    for (let i = 0; i < w; i += 24) {
        rect(c, "#ef8a66", x + i, y + 2, 22, 4)
        rect(c, "#7e4756", x + i + 16, y + 3, 3, 2)
    }
    rect(c, "#ffe2a2", x, y, w, 2)
    const edge = x === 0 ? x + w - 13 : x
    rect(c, "#202239", edge, y + 2, 13, 46)
    for (let i = 0; i < 4; i++) {
        rect(c, "#d08d5f", edge + 2, y + 3 + i * 11, 9, 5)
        rect(c, "#ffce78", edge + 2, y + 3 + i * 11, 9, 2)
    }
}

function runner(c, x, y, pose, boundary, onLedge) {
    // A windblown scarf and the shoe pose indicate motion even while paused.
    const rise = pose.velocity.y < 0
    // On a narrow landing keep the rear boot on the contact pixel.
    const stride = pose.grounded && (!onLedge || pose.overlap > 2) && boundary % 4 < 2
    rect(c, "#9b304a", x - 10, y + 18, 16, 5)
    rect(c, "#ff6e52", x - 12, y + 16 + boundary % 3, 14, 4)
    rect(c, ink, x + 2, y + 3, 20, 26)
    rect(c, ink, x, y + 7, 24, 11)
    rect(c, ink, x + 6, y, 12, 4)
    rect(c, "#fff4c9", x + 4, y + 4, 16, 14)
    rect(c, "#fff4c9", x + 7, y + 2, 10, 4)
    rect(c, "#efa660", x + 4, y + 14, 16, 5)
    rect(c, "#17344b", x + 8, y + 7, 14, 9)
    rect(c, "#72efdb", x + 11, y + 8, 5, 5)
    rect(c, "#f1ffed", x + 11, y + 8, 3, 2)
    rect(c, "#72efdb", x + 19, y + 8, 2, 4)
    rect(c, "#fd614d", x + 2, y + 18, 19, 4)
    rect(c, "#4c8f9f", x + 5, y + 22, 13, 6)
    rect(c, "#9cf0d3", x + 11, y + 22, 6, 6)
    for (const [left, lift] of [[1, rise || stride ? 4 : 0], [13, rise || stride ? 0 : 3]]) {
        rect(c, ink, x + left, y + 28 - lift, 10, 8)
        rect(c, "#e79a5c", x + left + 2, y + 31 - lift, 7, 3)
    }
}

export function shoreView() {
    const sky = shoreline()
    return function draw(canvas, data, side, boundary, inspect) {
        const c = canvas.getContext("2d", {alpha: false})
        const run = data[side], pose = run.boundaries[boundary]
        const x = pose.x * unit, y = top + pose.y * unit
        const feet = top + pose.feet_y * unit
        const w = data.size.x * unit
        const b = side === "trial"
        const color = b ? "#8fffdc" : "#d9cbff"
        c.save()
        c.imageSmoothingEnabled = false
        if (inspect) {
            // Keep the foot at a fixed height so a fall can be followed below the piers.
            c.translate(240, 133)
            c.scale(2.5, 2.5)
            c.translate(-x - w / 2, -feet)
        }
        rect(c, "#182545", -120, -120, 720, 920)
        c.drawImage(sky, 0, 0)
        for (const block of data.floor) pier(c, block)
        const ledge = data.ledge
        const end = (ledge.x + ledge.width) * unit
        const hasLedge = b || data.jump_rule
        if (hasLedge) {
            const left = ledge.x * unit, line = top + ledge.y * unit
            rect(c, "#163843", left, line, end - left, 8)
            rect(c, "#39ae96", left, line + 3, end - left, 3)
            rect(c, "#a0ffe1", left, line, end - left, 3)
            for (let i = left + 3; i < end - 3; i += 9) rect(c, "#185b61", i, line + 3, 3, 3)
        }
        for (const prev of run.boundaries.slice(Math.max(boundary - 6, 0), boundary)) {
            rect(c, ink, prev.x * unit + 10, top + prev.y * unit + 16, 5, 5)
            rect(c, color, prev.x * unit + 11, top + prev.y * unit + 17, 3, 3)
        }
        const onLedge = hasLedge && pose.grounded && pose.feet_y === ledge.y
        runner(c, x, y, pose, boundary, onLedge)
        if (inspect) {
            for (let i = x - 16 * unit; i < x + 20 * unit; i += unit)
                rect(c, "#1d18373f", i, feet - 9 * unit, .5, 15 * unit)
            c.strokeStyle = color
            c.lineWidth = 1
            c.strokeRect(x, y, w, feet - y)
            if (onLedge)
                rect(c, "#ffffad", Math.max(x, ledge.x * unit), feet, pose.overlap * unit, 2)
        }
        c.restore()
        if (y >= canvas.height && !inspect) {
            // Keep the exit visible without clamping the reported position.
            rect(c, ink, x - 24, 160, 72, 32)
            c.fillStyle = "#ffcf93"
            c.font = "bold 14px monospace"
            c.textAlign = "center"
            c.fillText("Feet " + pose.feet_y, x + w / 2, 176)
            for (let i = 0; i < 4; i++) rect(c, "#ffcf93", x + 5 + i*2, 181 + i*2, 14 - i*4, 2)
        }
    }
}
