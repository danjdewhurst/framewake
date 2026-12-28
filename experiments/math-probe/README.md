# Camera-relative math probe

This standalone package is outside the Framewake workspace. Blood 0.0.25 resolves
`.Blood` to [anomalyco/blood pkg/math at v0.0.25](https://github.com/anomalyco/blood/tree/427981f4d5a53da52eaa1f70b75170bd23c2de46/pkg/math).
The lock records package version 0.1.0 and the content hash.
[MIT, copyright 2026 Anomaly](https://github.com/anomalyco/blood/blob/427981f4d5a53da52eaa1f70b75170bd23c2de46/LICENSE).
The package needs only std. The probe exports one symbol for Wasm.

## Result

On Linux x86-64, native and Wasm passed in dev and release with Node 26.15.1
and wasm-ld 21.1.8. Both Wasm modules instantiated without imports.
The probe checks right-handed +Y up, -Z forward and a turn toward +X.
It subtracts i64 millimetres before converting to f32 metres. At ±1,000,000 km
this preserves a 1 mm offset as the nearest f32 to 0.001 m. Converting
absolute millimetres first loses it (return 0). At zero both methods
preserve it (return 6). Codes 1–5 mean a failed check.

Rebasing cannot guarantee millimetre resolution at all distances.
16,777,216 and 16,777,217 mm round to the same f32. Adding 1 mm to
16,384 m in f32 advances 1.953125 mm. At 32,768 m it advances zero.
Keep world coordinates separate and bound or check subtraction for arbitrary
i64 inputs. These fixtures cover axis-aligned views only.

## Reproduce

Use Bash from this directory with Blood 0.0.25, Clang, wasm-ld and Node.
Copy the package outside the workspace. Fetch once while online. An empty
cache fails offline even with the lock and the installed package signature.
Keep the scratch directory to rerun offline.

```bash
set -eu
scratch=$(mktemp -d "$HOME/.cache/math-probe.XXXXXXXX")
cp camera.blood package.blood package.lock "$scratch/"
cd "$scratch"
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
      const f = new WebAssembly.Instance(m, {}).exports.camera_probe
      require("node:assert/strict").deepEqual([f(1000000), f(-1000000), f(0)], [0, 0, 6])
    ' "$mode.wasm"
done
```
