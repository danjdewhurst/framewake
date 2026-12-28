"""Probe offline graphics APIs in sandboxed Chrome. No network or server required."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


PROBE = """async () => {
  const result = {scheme: location.protocol, secure: isSecureContext,
                  online: navigator.onLine, gpu: !!navigator.gpu};
  const gl = document.querySelector('canvas').getContext('webgl2');
  result.webgl2 = !!gl;
  if (gl) {
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    result.renderer = ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
    result.glsl = gl.getParameter(gl.SHADING_LANGUAGE_VERSION);
    gl.clearColor(1, 0, 1, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    const pixel = new Uint8Array(4);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
    result.rgba = [...pixel];
    result.glError = gl.getError();
  }
  if (navigator.gpu) {
    try {
      const adapter = await navigator.gpu.requestAdapter();
      result.adapter = !!adapter;
      if (adapter) {
        result.fallback = adapter.info?.isFallbackAdapter;
        const device = await adapter.requestDevice();
        result.device = !!device;
        device.destroy();
      }
    } catch (error) {
      result.error = String(error);
    }
  }
  return result;
}"""


def main():
    with TemporaryDirectory(dir=Path.home() / ".cache") as scratch, sync_playwright() as pw:
        path = Path(scratch) / "probe.html"
        path.write_text('<!doctype html><canvas width="1" height="1"></canvas>')
        browser = pw.chromium.launch(channel="chrome", headless=True, chromium_sandbox=True)
        try:
            page = browser.new_page(offline=True)
            page.goto(path.as_uri())
            print(browser.version, json.dumps(page.evaluate(PROBE)))
        finally:
            browser.close()


if __name__ == "__main__":
    main()
