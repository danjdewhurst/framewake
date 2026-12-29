// The report covers only the shared part of the two runs. Keep each
// difference attached to its destination while the playhead moves.
export function comparisonPanel($, seek) {
    const rows = ["Input","Courier","Trace","Collider"].map((name,index) => {
        const button = document.createElement("button")
        button.id = "diff"+name
        button.setAttribute("aria-keyshortcuts",index+1)
        const key = document.createElement("kbd")
        key.textContent = index+1
        const title = document.createElement("strong")
        const where = document.createElement("span")
        const detail = document.createElement("code")
        button.append(key,title,where,detail)
        $("changes").append(button)
        const row = {name,button,title,where,detail,at:null}
        button.onclick = () => seek(row.at)
        return row
    })
    function note(id,text) {
        $(id).hidden = !text
        $(id).textContent = text
    }
    function show(report,a,b) {
        const {shared,unusedSource,unusedCandidate,input} = report
        $("shared").textContent = shared ? "Boundaries 0–"+shared : "Boundary 0 only"
        note("extra",a===b ? "" : (a>b ? "A" : "B")+" only · "+(shared+1)+"–"+Math.max(a,b))
        note("unused",unusedSource || unusedCandidate ? "Unused inputs · A "+unusedSource+"  /  B "+unusedCandidate : "")
        for (const row of rows) {
            const {name,button,title,where,detail} = row
            const change = report[name.toLowerCase()]
            title.textContent = name
            button.disabled = !change
            detail.hidden = !change
            if (!change) {
                row.at = null
                where.textContent = !shared && (name==="Input" || name==="Trace") ? "No steps" : "Matched"
                detail.textContent = ""
            } else if (name==="Input") {
                // Input i produces boundary i+1. Show both coordinates.
                row.at = input.first+1
                title.textContent = "Input "+input.first
                where.textContent = "→ "+row.at
                detail.textContent = input.source+" → "+input.candidate+" · "+input.count+" changed"
            } else {
                row.at = change.at
                if (name==="Collider") title.textContent += " "+change.body
                where.textContent = change.at
                detail.textContent = change.detail.replace(" > "," → ")
            }
        }
    }
    function highlight(at) {
        for (const row of rows) {
            const current = row.at===at
            if (current!==row.button.hasAttribute("aria-current")) {
                if (current) row.button.setAttribute("aria-current","step")
                else row.button.removeAttribute("aria-current")
            }
        }
    }
    function select(number) {
        const {button} = rows[number-1]
        button.click()
        if (!button.disabled) button.scrollIntoView({block:"nearest"})
    }
    return {show,highlight,select}
}
