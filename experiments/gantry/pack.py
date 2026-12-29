"""Embed the two Blood modules and shared shaders in self-contained offline pages."""
import base64
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
art = here.parent / "gantryart"
out = Path(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "game"
if mode not in ("game", "display", "both"):
    raise SystemExit("expected game, display or both")
shader = {name: (art / f"{name}.glsl").read_text() for name in ("vert", "frag")}

# Both hosts compile the same shader bodies with a platform-specific prologue.
with (out / "shaders.h").open("x") as header:
    for name, body in shader.items():
        source = json.dumps("#version 330 core\n" + body)
        header.write(f"static const char *const yard_{name} = {source};\n")
    if mode != "game":
        delivery = (here / "samples/win.gtry").read_bytes()
        header.write("#ifdef GANTRY_DISPLAY_PROBE\n")
        header.write("static const unsigned char delivery[] = {")
        header.write(",".join(map(str, delivery)))
        header.write("};\n#endif\n")


def encoded(data):
    return 'decode("' + base64.b64encode(data).decode("ascii") + '")'


common = (art / "viewer.mjs", here / "engine.mjs", here / "timeline.mjs")
assets = f"""
    simulation: {encoded((out / "yard.wasm").read_bytes())},
    art: {encoded((out / "art.wasm").read_bytes())},
    vertex: {json.dumps(shader["vert"])}, fragment: {json.dumps(shader["frag"])}
"""


def page(name, html, modules, start):
    # All imports are single-line, local and named. Emit each dependency once.
    parts = []
    for path in (*common, *modules):
        parts.extend(line for line in path.read_text().splitlines() if not line.startswith("import "))
    parts.append("const decode = text => Uint8Array.from(atob(text), ch => ch.charCodeAt(0))")
    parts.append(start)
    script = "\n".join(parts)
    if "</script" in script.lower():
        raise ValueError("Unexpected script terminator")
    with (out / name).open("x") as dest:
        dest.write(html.replace("@@APP@@", script))


if mode != "display":
    template = (here / "index.html").read_text().replace("@@CSS@@", (here / "game.css").read_text())
    page("gantry.html", template, (here / "comparison.mjs", here / "game.mjs"), f"""
startGantry({{{assets}}}).catch(error => {{
    document.getElementById("headline").textContent = "Cannot start Gantry"
    document.getElementById("subhead").textContent = error.message
    document.getElementById("action").hidden = true
    document.getElementById("callout").hidden = false
    console.error(error)
}})
""")

if mode != "game":
    bench = here / "bench"
    page("display.html", (bench / "display.html").read_text(),
         (bench / "display_timer.mjs", bench / "display.mjs"),
         f"startDisplay({{{assets}}}, {encoded(delivery)}).catch(displayError)")
