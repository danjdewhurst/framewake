# Offline 3D renderer choices for #74

**Start with SDL2 and OpenGL 3.3 core on Linux, plus WebGL 2 in the page.**
This keeps the existing SDL2 runtime dependency and works with the browser API
that passed the local probe. The cost is two small renderers. Share geometry,
material data, transforms and test scenes. Keep GPU objects and presentation
timing out of Blood simulation state. Revisit Sokol when a second native API
is needed. A WebGPU-only page would fail on this test machine. A later
[comparison](../webgpu/README.md) drew two games with both browser backends
and keeps WebGL 2.

## Reproduce the browser check

From the repository root with Python Playwright, Chrome and a writable
`~/.cache`, run the [probe](alternatives.py) in a shell with a working Chrome sandbox.

```sh
env -u DISPLAY timeout 30s python3 experiments/render3d/alternatives.py
```

On 2026-12-28, three fresh launches on Linux x86-64 with Playwright 1.66.1
and headless Chrome 159.0.8154.112 gave the same result. Playwright opened a
temporary one-pixel HTML canvas over `file:` with networking disabled in the
browser context, sandbox enabled and no custom launch flags.

- `online=false`, `secure=true`. WebGL 2 reported GLSL ES 3.00 and ANGLE
  over Vulkan SwiftShader. Clearing to magenta returned RGBA
  `[255,0,255,255]` and GL error 0.
- `navigator.gpu` existed. Default `requestAdapter()` returned `null`, so
  no device was requested. The [WebGPU specification](https://www.w3.org/TR/webgpu/#dom-gpu-requestadapter)
  allows this. [Local file trust](https://www.w3.org/TR/secure-contexts/#is-origin-trustworthy)
  can also vary by browser. This does not establish why the adapter was absent.

This tests API access and software clear/readback only. It does not test
shader compilation, a complete game export, hardware speed or native contexts.
No other browser, Windows or macOS run was made.

## Integration and maintenance

**SDL2 + GL / WebGL 2.** Framewake owns both bindings, resource lifetimes
and shader tests. Extend the [desktop host](../../desktop/README.md) with a
distinct GL window path under the same main-thread owner.
[Request and verify](https://wiki.libsdl.org/SDL2/SDL_GL_SetAttribute)
the profile and depth buffer. [Resolve functions](https://wiki.libsdl.org/SDL2/SDL_GL_GetProcAddress)
after making the context current and reload on recreation, especially on
Windows. Check version support even if pointers resolve. Use
[GLSL 330 core](https://registry.khronos.org/OpenGL/specs/gl/GLSLangSpec.3.30.pdf)
and [WebGL 2](https://registry.khronos.org/webgl/specs/latest/2.0/)
GLSL `#version 300 es` with explicit fragment precision. Share a restricted
shader body and compile both variants in tests. Embed script, shaders, assets
and Wasm as in the [existing exporter](../../webexport/checkout.blood).
Avoid runtime fetches. Report a missing context and rebuild resources on
restoration. [SDL2](https://wiki.libsdl.org/SDL2/FrontPage) is zlib licensed.
No new shader SDK is needed for this path.

**Sokol.** [floooh/sokol](https://github.com/floooh/sokol) provides zlib-licensed
C headers. Compile the implementation once per target with a small Blood ABI.
[Graphics alone](https://raw.githubusercontent.com/floooh/sokol/master/sokol_gfx.h)
leaves the window, context and presentation to Framewake. Keep SDL2 or
budget for replacing the host with sokol_app. The latter's Linux GL path
normally needs X11 and GL development files.
[Shader generation](https://github.com/floooh/sokol-tools/blob/master/docs/sokol-shdc.md)
can turn one annotated source into GLSL ES 300, HLSL, Metal and WGSL.
The documented desktop GLSL targets are 410 and 430. Do not promise 3.3
with this generator. A manual shader path would need separate backend
validation. The optional [MIT tools](https://github.com/floooh/sokol-tools)
include an [11.1 MB Linux compiler](https://github.com/floooh/sokol-tools-bin/blob/master/bin/linux/sokol-shdc)
at inspection time. It stays on the build machine. A shared C web path adds
Emscripten and a Wasm bridge to Blood. [SINGLE_FILE](https://emscripten.org/docs/tools_reference/settings_reference.html#single-file)
can embed Wasm. Test the final HTML for side files and offline startup.
Keeping direct WebGL 2 avoids that toolchain but retains a second renderer.

**WebGPU.** Share WGSL between a native C ABI and the browser's own WebGPU
implementation. Embed WGSL in the HTML. Framewake still owns surface creation,
async adapter and device acquisition, error callbacks, device loss and
recreation. Keep WebGL 2 and its shaders for unavailable adapters or failed
devices. A native library cannot supply a missing browser adapter.

- [Google Dawn](https://github.com/google/dawn) provides Tint and Vulkan,
  D3D12 and Metal backends under BSD-3-Clause. [Source builds](https://dawn.googlesource.com/dawn/+/refs/heads/main/docs/building.md)
  add C++, dependency checkout and GN or CMake. Check separate dependency
  terms, including WARP if used. The [Ubuntu Release archive](https://github.com/google/dawn/releases/expanded_assets/v20261225.195847)
  was 24.8 MB at v20261225.195847.
- [gfx-rs/wgpu-native](https://github.com/gfx-rs/wgpu-native) wraps wgpu-core.
  Its [manifest](https://github.com/gfx-rs/wgpu-native/blob/trunk/Cargo.toml)
  lists MIT OR Apache-2.0, Rust/Cargo, bindgen and default WGSL, Vulkan,
  DX12 and Metal support. The [Linux x86-64 release ZIP](https://github.com/gfx-rs/wgpu-native/releases/expanded_assets/v29.0.1.1)
  was 15.2 MB at v29.0.1.1.

Pin matching headers and binaries, cache dependencies for offline builds
and retain required notices for redistributed components. Archive sizes
are download costs. Neither linked size nor compile time was measured.
For Windows consider D3D11 via Sokol or D3D12 via WebGPU. For macOS prefer
Metal through either library because [Apple deprecated OpenGL in 10.14](https://developer.apple.com/library/archive/documentation/GraphicsImaging/Conceptual/OpenGL-MacProgGuide/opengl_intro/opengl_intro.html).

## Local prerequisites checked

```sh
blood --version
dpkg-query -W libsdl2-2.0-0
ldconfig -p | grep -E 'libSDL2-2.0|libGL[.]so|libvulkan[.]so|dawn|wgpu'
pkg-config --modversion sdl2 gl
for tool in cargo cmake ninja emcc sokol-shdc; do command -v "$tool" || echo "$tool absent"; done
```

Blood 0.0.25, Cargo, SDL2 2.32.10, libGL.so.1 and libvulkan.so.1 were present.
Neither SDL2 nor GL had pkg-config metadata. The existing runtime ABI avoids
those headers. No Dawn or wgpu library appeared in the loader cache.
CMake, Ninja, emcc and sokol-shdc were absent from PATH. No third-party SDK
was installed, built or timed. Loader presence alone proves no device support.
