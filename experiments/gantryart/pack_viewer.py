"""Embed the local renderer, sample packs and notices with each offline viewer."""
from base64 import b64encode
from html import escape
import json
from pathlib import Path
import shutil
import struct
import sys

art = Path(__file__).resolve().parent
app, folder, *options = sys.argv[1:]
native = app == "skyview" and options == ["--native"]
if options and not native:
    raise SystemExit("unknown viewer option")
out = Path(folder)
if app == "deckview":
    prefix, define, start = "deck", "DECK_PACK", "startViewer"
    names = {"beacon": "beacon", "parcel": "original"}
    scripts = ("deck.mjs", "inspect.mjs")
elif app == "jumpview":
    prefix, define, start = "jump", "JUMP_SCENE", "startInspector"
    names = {name: name for name in ("original", "visual", "trial")}
    scripts = ("flight.mjs", "readout.mjs", "inspect.mjs")
elif app == "skyview":
    prefix, define, start = "sky", "SKY_SCENE", "startSkyhook"
    names = {}
    scripts = ("player.mjs", "inspect.mjs")
elif app == "bloodrush":
    prefix, define, start = "rush", "RUSH_SCENE", "startRush"
    names = {}
    scripts = ("../material3d/shadow.mjs", "bridge.mjs", "controls.mjs", "play.mjs")
else:
    raise SystemExit("unknown viewer")
here = art.parent/app
fonts = here.parents[1]/"site/public"
compiler = Path(shutil.which("blood")).resolve().parent
shader_dir = here if app in ("skyview", "bloodrush") else art
vertex_dir = here.parent/"skyview" if app == "bloodrush" else shader_dir
shaders = {name: f"#define {define}\n"+(folder/f"{name}.glsl").read_text()
           for name, folder in (("vert",vertex_dir),("frag",shader_dir))}
if app == "bloodrush":
    lighting = here.parent/"material3d"
    shaders["frag"] = "\n".join([(lighting/"tonemap.glsl").read_text(), (lighting/"steel.glsl").read_text(),
                                 (lighting/"shadow.glsl").read_text(), shaders["frag"]])
samples = {key: (out/f"{name}.pack").read_bytes() for key,name in names.items()}

with (out/f"{prefix}_assets.h").open("x") as header:
    for name, source in shaders.items():
        code = json.dumps("#version 330 core\n"+source)
        header.write(f"static const char *const {prefix}_{name} = {code};\n")
    for name, raw in samples.items():
        words = struct.unpack(f"<{len(raw)//4}i",raw)
        header.write("static const int32_t "+name+"_words[] = {"+",".join(map(str,words))+"};\n")


licenses = [("Framewake",here.parents[1]/"LICENSE")]
if not native:
    licenses.append(("Inter",fonts/"inter-license.txt"))
licenses += [("Blood 0.0.25 / "+name,compiler/name)
             for name in ("LICENSE","THIRD-PARTY-NOTICES.md","UNICODE-LICENSE.txt")]
notices = "\n\n".join(name+"\n\n"+path.read_text() for name,path in licenses)
(out/"NOTICES.txt").write_text(notices)
if native:
    raise SystemExit(0)


def encoded(data):
    return b64encode(data).decode("ascii")


assets = {name: encoded(raw) for name, raw in samples.items()}
assets.update(shaders, wasm=encoded((out/f"{prefix}.wasm").read_bytes()))
modules = [art/"viewer.mjs", *(here/script for script in scripts)]
code = "\n".join(line for path in modules for line in path.read_text().splitlines()
                 if not line.startswith("import "))
code += "\n"+start+"("+json.dumps(assets)+").catch(showFailure)\n"
if "</script" in code.lower():
    raise ValueError("Unexpected script terminator")
style = (here/"viewer.css").read_text().replace("@@FONT@@",encoded((fonts/"inter.woff2").read_bytes()))
html = (here/"index.html").read_text().replace("@@LICENSE@@",escape(notices))
(out/f"{app}.html").write_text(html.replace("@@CSS@@",style).replace("@@SCRIPT@@",code))
