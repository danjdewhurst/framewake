// jump_view writes 40 signed words. A null row is outside the observed
// interval. A spawn row has an actor and a support but no incoming trace.
export const element = id => document.getElementById(id)
const units = value => value.toLocaleString("en-US")

function contacts(row) {
    const faces = ["−X","+X","−Y","+Y","−Z","+Z"]
    return faces.flatMap((face,i) => row[18+i] ? [face+" · "+row[18+i]] : []).join(", ") || "None"
}

export function metrics(pane, at) {
    const {clip, row, empty, values, canvas} = pane
    const observed = clip && at <= clip.end
    empty.hidden = Boolean(observed)
    canvas.hidden = !observed
    if (!observed) {
        empty.firstElementChild.textContent = clip ? "No observation" : "No revision"
        empty.lastElementChild.textContent = clip ?
            "This run ended at "+clip.end+"." : "Choose a sample or drop a deck here."
    }
    const traced = observed && at > 0
    values[0].textContent = traced ? units(row[12]) : "—"
    values[1].textContent = traced ? units(row[15]) : "—"
    values[2].textContent = observed ? row[11] || "Air" : "—"
    values[3].textContent = traced ? contacts(row) : "—"
    const hit = Boolean(traced && row[12] !== row[15])
    values[1].classList.toggle("hit",hit)
    values[3].classList.toggle("hit",hit)
}

function marker(id, name, at) {
    const button = element(id)
    button.hidden = at < 0
    button.textContent = name+" "+at
    button.value = at
}

// Mark the first changed limit, even if there was an earlier contact
// that did not constrain the movement. No marker outside the paired span.
export function setTimeline(a, b) {
    const end = Math.max(a.end,b?.end ?? 0)
    const paired = b ? Math.min(a.end,b.end) : 0
    element("coverage").textContent = b ?
        "Compared 0–"+paired+" · "+(end-paired)+" unpaired" : "Original 0–"+end
    const marks = b?.meta
    marker("box","Collider",marks?.[4] ?? -1)
    const order = [8,4,5,6,7]
    const names = ["First block","Collider","Courier","Trace","Contact"]
    const index = marks ? order.findIndex(i => marks[i] >= 0) : -1
    marker("first",names[index] ?? "",index < 0 ? -1 : marks[order[index]])
    element("box").hidden ||= index === 1
    const falls = [a,b].filter(clip => clip?.meta[2] === 1).map(clip => clip.end)
    marker("fell","Fall",falls.length ? Math.min(...falls) : -1)
    element("total").textContent = "/ "+end
    element("seek").max = end
    const bars = document.querySelectorAll(".track i")
    bars[0].style.width = 100*a.end/end+"%"
    bars[1].style.width = b ? 100*b.end/end+"%" : "0%"
    const ticks = document.querySelector(".ticks")
    ticks.replaceChildren()
    for (let i=0; i<=4; ++i) {
        const tick = document.createElement("span")
        const at = Math.round(end*i/4)
        tick.style.left = 100*at/end+"%"
        tick.textContent = at
        ticks.append(tick)
    }
    return end
}

export function explain(at, a, b) {
    if (!at) return "Spawn · Input 0 replaces the course with a launch and a landing deck."
    if (!b.clip) return "Original only. Choose a revision to repeat the same jump."
    if (at > Math.min(a.clip.end,b.clip.end)) {
        const remaining = at > a.clip.end ? b : a
        if (at === remaining.clip.end && remaining.clip.meta[2] === 1)
            return (remaining === a ? "A" : "B")+" fell here. The other run ended earlier."
        return "Only one run reached this boundary. No comparison is possible."
    }
    const marks = b.clip.meta
    const x = a.row, y = b.row
    if ((x[9]^y[9]) & 16) {
        const press = x[9] & 16 ? "A" : "B"
        return "Input "+(at-1)+" · "+press+" pressed jump. Both runs use the same deck."
    }
    if (x[12] > 0 && x[12] === y[12] && x[15] < x[12] && y[15] === y[12] &&
        x[19] && x[19] === y[20] && y[11] === y[20] && !y[10]) {
        return "Input "+(at-1)+" · A hit the side of deck "+x[19]+" after "+units(x[15])+
            " units. B moved all "+units(y[15])+" and landed on top."
    }
    if (marks[8] === at) {
        for (let i=0; i<3; ++i) {
            const want = 12+i, moved = 15+i
            if ((x[want] !== x[moved] || y[want] !== y[moved]) &&
                (x[want] !== y[want] || x[moved] !== y[moved])) {
                const axis = "XYZ"[i]
                const describe = row => units(row[moved])+" of "+units(row[want])
                if (x[want] === y[want] && x[want] > 0 && x[moved] === x[want] && y[19+2*i])
                    return "Input "+(at-1)+" · Deck "+y[19+2*i]+" stopped B after "+
                        describe(y)+" units along +"+axis+". A moved the full distance."
                return "Input "+(at-1)+" · Motion along "+axis+" first differs here. A moved "+
                    describe(x)+" units and B moved "+describe(y)+"."
            }
        }
    }
    if (marks[4] === at) return "The landing box first differs here. Input "+(at-1)+" installs the decks."
    if (marks[7] === at) return "Input "+(at-1)+" produced the first different contact or support."
    const fell = [a,b].filter(p => p.clip.end === at && p.clip.meta[2] === 1)
    if (fell.length) return fell.length === 2 ? "Both couriers fell." :
        (fell[0] === a ? "A" : "B")+" fell. This is the last paired boundary."
    if (marks[5] < 0 && marks[6] < 0)
        return "Courier and movement traces match throughout the compared interval."
    if (marks[5] < 0) return "Only the movement trace differs. Its first change is at boundary "+marks[6]+"."
    if (marks[5] > at) return "The courier still matches. Its first change is at boundary "+marks[5]+"."
    return "Input "+(at-1)+" · The first courier change was at boundary "+marks[5]+"."
}

export function showTrace(at, a, b) {
    const body = document.querySelector("#details tbody")
    body.replaceChildren()
    element("title").textContent = "Boundary "+at
    const headers = document.querySelector("#details thead tr").cells
    headers[1].textContent = a.name
    headers[2].textContent = b.name
    function field(name, read, incoming = false) {
        const tr = body.insertRow()
        const th = document.createElement("th")
        th.scope = "row"
        th.textContent = name
        tr.append(th)
        const entries = [a,b].map(({clip,row}) => {
            const value = !clip || at > clip.end || (incoming && !at) ? "—" : String(read(row))
            tr.insertCell().textContent = value
            return value
        })
        tr.classList.toggle("changed",!entries.includes("—") && entries[0] !== entries[1])
    }
    const vector = i => row => row.subarray(i,i+3).join("  /  ")
    field("Input", row => (at-1)+" · mask "+row[9],true)
    field("Support before", row => row[10],true)
    field("Support here", row => row[11])
    field("Can jump before", row => row[39] ? "Yes" : "No",true)
    field("Requested XYZ",vector(12),true)
    field("Moved XYZ",vector(15),true)
    field("Contact faces",contacts,true)
    field("Courier min",vector(24))
    field("Courier max",vector(27))
    field("Velocity",vector(30))
    field("Deck ID",row => row[3])
    field("Deck min",vector(33))
    field("Deck max",vector(36))
    const first = ["box","courier","trace","contact","limit"].map((label,i) => {
        const at = b.clip?.meta[i+4]
        return label+" "+(at >= 0 ? at : "—")
    })
    element("changes").textContent = element("coverage").textContent+
        (b.clip ? ". First changes in paired data · "+first.join(", ")+".": "")
    element("details").showModal()
}
