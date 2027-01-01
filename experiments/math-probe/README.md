# Camera-relative math probe

This standalone package is outside the Framewake workspace. Blood 0.0.25 resolves
`.Blood` to [anomalyco/blood pkg/math at v0.0.25](https://github.com/anomalyco/blood/tree/427981f4d5a53da52eaa1f70b75170bd23c2de46/pkg/math).
The lock records package version 0.1.0 and the content hash.
[MIT, copyright 2026 Anomaly](https://github.com/anomalyco/blood/blob/427981f4d5a53da52eaa1f70b75170bd23c2de46/LICENSE).
The package needs only std. The probe exports one symbol for Wasm.

## Result

On Linux x86-64, native and Wasm passed in dev and release with Node 26.15.1
and wasm-ld 21.1.8. Both Wasm modules instantiated without imports in Node
and in an offline Chrome 159.0.8154.112 page.
The probe checks right-handed +Y up, -Z forward and a turn toward +X.
It subtracts i64 millimetres before converting to f32 metres. At ±50 km and ±1,000,000 km
this preserves a 1 mm offset as the nearest f32 to 0.001 m. Converting
absolute millimetres first loses it (return 0). At zero both methods
preserve it (return 6). Codes 1–5 mean a failed check.

Rebasing cannot guarantee millimetre resolution at all distances.
16,777,216 and 16,777,217 mm round to the same f32. Adding 1 mm to
16,384 m in f32 advances 1.953125 mm. At 32,768 m it advances zero.
Keep world coordinates separate and bound or check subtraction for arbitrary
i64 inputs. These fixtures cover axis-aligned views only.

Keep this package optional. The camera transforms passed these cases, but
the dependency requires an initial fetch. No game or renderer depends on
this probe. A production decision would need offline distribution of the
locked source, its licence and tests for the required matrix conventions.
See [the scalar coordinate experiment](../coordinates/README.md).

In one build on the AMD Ryzen 7 3800X Linux x86-64 VM, the dev and release
Wasm modules measured 10,630 and 4,275 bytes. Wall time was 1.06 s and
0.23 s respectively. This measures one two-worker `blood build` per mode
after the native tests, with the package cache populated, including
compilation and linking. These are whole-probe costs. The measurement
does not isolate the dependency overhead or include the initial download.

## Reproduce

Use Bash from this directory with Blood 0.0.25, Clang, wasm-ld and Node.
Copy the package outside the workspace. Keep both caches beside it, because
Blood refuses a cache inside a package. Fetch once while online. An empty
cache fails offline even with the lock and the installed package signature.
Keep the scratch directory to rerun offline.

```bash
set -eu
scratch=$(mktemp -d "$HOME/.cache/math-probe.XXXXXXXX")
mkdir "$scratch/probe"
cp camera.blood package.blood package.lock "$scratch/probe/"
cd "$scratch/probe"
export BLOOD_THREADS=2 BLOOD_PKG_CACHE="$scratch/cache" XDG_CACHE_HOME="$scratch/xdg"
cp package.lock expected.lock
timeout 120 blood pkg fetch
cmp package.lock expected.lock
export BLOOD_OFFLINE=1
export BLOOD_WASM_LD="$(command -v wasm-ld)"
timeout 60 blood check --frozen
timeout 60 blood lint --frozen
for mode in dev release; do
    timeout 90 blood test --engine native --frozen --"$mode"
    timeout 90 blood build probe --target wasm32-unknown-unknown --emit cdylib --frozen --"$mode" -o "$mode.wasm"
    timeout 10 node -e '
      const m = new WebAssembly.Module(require("node:fs").readFileSync(process.argv[1]))
      require("node:assert/strict").deepEqual(WebAssembly.Module.imports(m), [])
      const f = new WebAssembly.Instance(m, {}).exports.camera_probe
      require("node:assert/strict").deepEqual([f(1000000), f(-1000000), f(50), f(-50), f(0)], [0, 0, 0, 0, 6])
    ' "$mode.wasm"
done
```

With Python Playwright and Chrome installed, run the same five calls in a
fresh offline page from the same directory. No server is needed.

```sh
python3 - <<'PY'
from playwright.sync_api import sync_playwright
from pathlib import Path
import base64
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome',headless=True,chromium_sandbox=True)
    pg=b.new_page(offline=True)
    for mode in ['dev','release']:
        data=base64.b64encode(Path(mode+'.wasm').read_bytes()).decode()
        assert pg.evaluate("""data => {
            const m=new WebAssembly.Module(Uint8Array.from(atob(data),c=>c.charCodeAt(0)))
            if (WebAssembly.Module.imports(m).length) throw Error('unexpected imports')
            const f=new WebAssembly.Instance(m,{}).exports.camera_probe
            return [f(1000000), f(-1000000), f(50), f(-50), f(0)]
        }""",data)==[0,0,0,0,6]
    print('Offline camera probe passed in Chrome',b.version)
    b.close()
PY
```
