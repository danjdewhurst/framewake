// Each export carries one copy of the game, irrespective of how often it
// has been edited and re-saved. Only validated bytes are carried between runs.
export function pack(page, wasm, code, project) {
    const data = JSON.stringify(project).replaceAll("<", "\\u003c")
    const shell = JSON.stringify(page).replaceAll("<", "\\u003c")
    const fields = {SHELL: shell, WASM: wasm, CODE: code, PROJECT: data}
    return page.replace(/@@(SHELL|WASM|CODE|PROJECT)@@/g, (_, key) => fields[key])
}
