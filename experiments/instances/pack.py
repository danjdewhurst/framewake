"""Embed identical shaders in the native executable and the offline harness."""
from base64 import b64encode
from json import dumps
from pathlib import Path

target = Path("target")
shaders = {s: Path(s + ".glsl").read_text() for s in ("vertex", "fragment")}
(target / "shaders.h").write_text("".join(
    f'static const char *{stage} = "#version 330 core\\n" {dumps(source)};\n'
    for stage, source in shaders.items()
))
wasm = b64encode((target / "tiles.wasm").read_bytes()).decode()
(target / "instances.html").write_text(
    '<!doctype html><meta charset="utf-8"><title>Instance probe</title><script>\n'
    f'const shaders = {dumps(shaders)}, encoded = "{wasm}"\n'
    + Path("web.js").read_text() + '</script>\n'
)
