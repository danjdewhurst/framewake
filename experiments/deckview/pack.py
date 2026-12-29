"""Embed only the two built-in packs and the local renderer in each host."""
from base64 import b64encode
from html import escape
import json
from pathlib import Path
import shutil
import struct
import sys

here = Path(__file__).resolve().parent
art = here.parent/"gantryart"
fonts = here.parents[1]/"site/public"
compiler = Path(shutil.which("blood")).resolve().parent
out = Path(sys.argv[1])
shaders = {name: "#define DECK_PACK\n"+(art/f"{name}.glsl").read_text() for name in ("vert","frag")}
samples = {"beacon": (out/"beacon.pack").read_bytes(), "parcel": (out/"original.pack").read_bytes()}

with (out/"deck_assets.h").open("x") as header:
    for name, source in shaders.items():
        code = json.dumps("#version 330 core\n"+source)
        header.write(f"static const char *const deck_{name} = {code};\n")
    for name, raw in samples.items():
        words = struct.unpack(f"<{len(raw)//4}i",raw)
        header.write("static const int32_t "+name+"_words[] = {"+",".join(map(str,words))+"};\n")


def encoded(data):
    return b64encode(data).decode("ascii")


assets = {name: encoded(raw) for name, raw in samples.items()}
assets.update(shaders, wasm=encoded((out/"deck.wasm").read_bytes()))
modules = (art/"viewer.mjs", here/"deck.mjs", here/"inspect.mjs")
code = "\n".join(line for path in modules for line in path.read_text().splitlines()
                 if not line.startswith("import "))
code += "\nstartViewer("+json.dumps(assets)+").catch(showFailure)\n"
style = (here/"viewer.css").read_text().replace("@@FONT@@",encoded((fonts/"inter.woff2").read_bytes()))
licenses = [("Framewake",here.parents[1]/"LICENSE"), ("Inter",fonts/"inter-license.txt")]
licenses += [("Blood 0.0.25 / "+name,compiler/name)
             for name in ("LICENSE","THIRD-PARTY-NOTICES.md","UNICODE-LICENSE.txt")]
notices = "\n\n".join(name+"\n\n"+path.read_text() for name,path in licenses)
(out/"NOTICES.txt").write_text(notices)
html = (here/"index.html").read_text().replace("@@LICENSE@@",escape(notices))
(out/"deckview.html").write_text(html.replace("@@CSS@@",style).replace("@@SCRIPT@@",code))
