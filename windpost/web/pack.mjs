// Each export carries one copy of the game, irrespective of how often it
// has been edited and re-saved. Only validated bytes are carried between runs.
export function pack(page, wasm, code, project, assets = null) {
    const json = value => JSON.stringify(value).replaceAll("<", "\\u003c")
    const shell = json(page)
    const fields = {SHELL: shell, WASM: wasm, CODE: code, PROJECT: json(project), ASSETS: json(assets)}
    return page.replace(/@@(SHELL|WASM|CODE|PROJECT|ASSETS)@@/g, (_, key) => fields[key])
}
