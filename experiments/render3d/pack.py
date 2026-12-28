"""Embed the same GLSL sources for both hosts. No network or CDN."""
from base64 import b64encode
from json import dumps
from pathlib import Path

target = Path("target")
shaders = {name: Path(name + ".glsl").read_text() for name in ("vertex", "fragment")}
(target / "shaders.h").write_text("".join(
    f"static const char *{name} = {dumps(source)};\n" for name, source in shaders.items()))
page = Path("page.html").read_text().replace("@SCRIPT@", Path("web.js").read_text())
page = page.replace("@SHADERS@", dumps(shaders))
page = page.replace("@WASM@", b64encode((target / "deck.wasm").read_bytes()).decode())
(target / "hangar.html").write_text(page)
