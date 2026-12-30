"""Embed the same game and indicator shaders for the two local probes."""

import base64
import json
from pathlib import Path
import sys

work = Path(sys.argv[1])
sources = {}
for game, folder in (("yard", "../gantryart"), ("sky", "../skyview"), ("net", ".")):
    for stage in ("vert", "frag"):
        name = f"net.{stage}" if game == "net" else f"{stage}.glsl"
        sources[f"{game}_{stage}"] = (Path(folder) / name).read_text()
with (work / "shaders.h").open("w") as header:
    for name, src in sources.items():
        print(f'static const char {name}[] = "#version 330 core\\n" {json.dumps(src)};', file=header)
wasm = base64.b64encode((work / "mesh.wasm").read_bytes()).decode("ascii")
page = (Path("index.html").read_text()
        .replace("/*BUNDLE*/", f'const shaders={json.dumps(sources)}, encoded="{wasm}"')
        .replace("/*HOST*/", Path("web.js").read_text()))
(work / "bin" / "meshes.html").write_text(page)
