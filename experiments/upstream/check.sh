#!/usr/bin/env bash
# Optional developer comparison. Requires a previously populated Blood
# package cache. Never fetch packages or modify the project workspace.
set -euo pipefail
umask 077
export BLOOD_OFFLINE=1 GIT_ALLOW_PROTOCOL=file GIT_NO_LAZY_FETCH=1
case "$(blood --version)" in
    'blood 0.0.25 '*) ;;
    *) echo "Use Blood 0.0.25" >&2; exit 1 ;;
esac
work=$(mktemp -d "${TMPDIR:-/tmp}/framewake-upstream.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
(
cd "$work"
cat >package.blood <<'BLOOD'
Package {
    name: "sample"
    caps: [.Fs]
    ffi: Ffi { symbols: ["measure"] }
    deps: [
        Dep { name: "timeline", source: .Blood }
        Dep { name: "ui.tokens", source: .Blood }
        Dep { name: "materials", source: .Blood }
        Dep { name: "audio.sfx", source: .Blood, caps: [.Fs] }
    ]
    grants: [Grant { via: ["audio.sfx", "audio"], caps: [.Fs] }]
}
BLOOD
cat >entry.blood <<'BLOOD'
namespace sample
@export("measure")
pub fn measure(fg: u32) -> i32 {
    let .Ok(base) = try timeline.Timebase.new(60, 1) else { return -1 }
    if base.ns_to_frame(16_666_666) != 1 { return -2 }
    if !ui.tokens.meets_aa(fg,0) { return 0 }
    let catalog = materials.catalog()
    if catalog.len() == 0 { return -3 }
    let track = audio.sfx.Track.new(20_000_000,48000)
    track.tap(0,680.0,0.44,12.0,0.2,0.0,0.5)
    let count = 0i32
    for sample in track.samples { if sample != 0.0 { count += 1 } }
    count
}
BLOOD
blood pkg lock --offline
python3 -IB - <<'PY'
from pathlib import Path
import re

lock = Path('package.lock').read_text()
commits = re.findall(r'commit: "([^"]+)"', lock)
if commits != ['427981f4d5a53da52eaa1f70b75170bd23c2de46'] * 6:
    raise SystemExit("Unexpected upstream packages. Check the compiler and package cache.")
PY
blood check --frozen .
blood build sample --emit cdylib --release --frozen -o probe.so
blood build sample --emit cdylib --target wasm32-unknown-unknown --release --frozen -o probe.wasm
wc -c probe.so probe.wasm
python3 -IB - <<'PY'
import ctypes

lib = ctypes.CDLL('./probe.so')
lib.measure.argtypes = [ctypes.c_uint32]
lib.measure.restype = ctypes.c_int32
result = [lib.measure(0xffffff), lib.measure(0)]
print('Linux samples', result)
if result != [1150, 0]:
    raise SystemExit("Unexpected Linux result")
PY
node --input-type=module <<'JS'
import {readFileSync} from 'node:fs'
const mod = await WebAssembly.compile(readFileSync('probe.wasm'))
if (WebAssembly.Module.imports(mod).length) throw Error('Unexpected Wasm import')
const {exports: api} = await WebAssembly.instantiate(mod)
api.__wasm_call_ctors()
const result = [api.measure(0xffffff), api.measure(0)]
console.log('Wasm samples', result)
if (result[0] !== 1150 || result[1] !== 0) throw Error('Unexpected Wasm result')
JS
)
