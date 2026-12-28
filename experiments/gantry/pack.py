"""Embed the two Blood modules and shared shaders in one offline page."""
import base64
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
art = here.parent / "gantryart"
out = Path(sys.argv[1])
shader = {name: (art / f"{name}.glsl").read_text() for name in ("vert", "frag")}

# Both hosts compile the same shader bodies with a platform-specific prologue.
with (out / "shaders.h").open("x") as header:
    for name, body in shader.items():
        source = json.dumps("#version 330 core\n" + body)
        header.write(f"static const char *const yard_{name} = {source};\n")


def wasm(name):
    encoded = base64.b64encode((out / f"{name}.wasm").read_bytes()).decode("ascii")
    return f'decode("{encoded}")'


# All imports are single-line, local and named. The combined module has
# one definition of each export and performs no network requests.
parts = []
for path in (art / "viewer.mjs", here / "engine.mjs", here / "game.mjs"):
    lines = path.read_text().splitlines()
    parts.extend(line for line in lines if not line.startswith("import "))
parts.append(f"""
const decode = text => Uint8Array.from(atob(text), ch => ch.charCodeAt(0))
startGantry({{
    simulation: {wasm("yard")}, art: {wasm("art")},
    vertex: {json.dumps(shader["vert"])}, fragment: {json.dumps(shader["frag"])}
}}).catch(error => {{
    document.getElementById("headline").textContent = "Cannot start Gantry"
    document.getElementById("subhead").textContent = error.message
    document.getElementById("action").hidden = true
    document.getElementById("callout").hidden = false
    console.error(error)
}})
""")
script = "\n".join(parts)
if "</script" in script.lower():
    raise ValueError("Unexpected script terminator")
html = (here / "index.html").read_text().replace("@@CSS@@", (here / "game.css").read_text())
with (out / "gantry.html").open("x") as page:
    page.write(html.replace("@@APP@@", script))
