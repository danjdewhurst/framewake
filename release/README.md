# Build the offline downloads

Use a clean local checkout on Linux x86-64. Run from the repository root.
Install the following tools in advance.

- Python 3.10 or newer, Git, tar, GNU binutils (`strip` and `readelf`)
- Blood 0.0.25 with its standard library and notices beside the compiler
- Clang, LLVM LLD including `wasm-ld`, and Node.js on PATH

Use a new output directory under an existing parent. The temporary directory
must allow executables. Set `TMPDIR` if needed.

```sh
export BLOOD_THREADS=2
mkdir -p target
python3 release/build.py target/downloads
(cd target/downloads && sha256sum -c SHA256SUMS)
```

The builder prints the commit and unpacks a local Git archive in temporary
storage. It sets `BLOOD_OFFLINE=1` and uses `BLOOD_CPU=generic` for Linux only.
WebAssembly uses Blood's default target settings. All four WebAssembly
modules and all nine native programs use release mode. The native Clang
wrapper disables packed relative relocations because they require a newer
loader than glibc 2.34. The builder checks the stripped binaries' glibc
version requirements with `readelf`. This check does not run an older loader.

The output contains Studio (`framewake.html`), `crossing.html`, `tidewatch.html`,
`firefly.html`, `windpost.html`, `framewake-linux-x86_64.tar.gz` and `SHA256SUMS`.
Open the HTML files directly in a WebAssembly browser. See the
[Linux quick start](linux.md) for the games and sample files. The builder
creates no tag and publishes nothing.

## Verify the package

Use Bash, GNU coreutils, sed, diffutils and SDL2 2.0.18 or newer in the
2.x series. Run from the source commit that produced the downloads.
Verify only trusted local builds. This runs the packaged code.

```sh
release/verify.sh target/downloads
```

The check covers destination refusal, the file lists and checksums, notices,
documentation, embedded WebAssembly, CLI smoke tests and regenerated samples.
It rebuilds Windpost from the source commit and the other four HTML files
from their embedded modules. It compares each complete page, including its
startup code, styles and licence text.
The Firefly check compares the demo with `climb.json` and confirms the loss
in `glide.json`. It branches at tick 90 and checks that a failed import leaves
both flights intact.

The Windpost check matches the packaged maps and inputs against the
browser module, repairs the ledge and undoes the change. The native
check replays the seed 42 fall and verifies both repairs.
It checks the first difference, the number of changed poses and the final
outcomes. It compares the jump image and two paused views with the reference
images. The player must also reproduce `demo.keys` from SDL events.

The packaged generator runs with an empty executable search path. The check
compares the files in the new project with the source inventory, builds
both native Firefly programs and compares the recordings and still images.
It compiles Firefly to WebAssembly again from the generated project,
then compares both the module and the complete HTML file with the download.
Use the same Blood and LLVM tools as the builder for this byte comparison.
All four players run with dummy SDL video and audio.
No display is needed.
The checksums detect changes against a trusted copy of the manifest.
They cannot establish who built a download.

To compare independent builds, use the same commit, toolchain and system
libraries. Tar entries have fixed ownership, modes and order. Tar and gzip
use the commit time. A different linker, compiler or compression library
can change the output.

```sh
release/test.sh
```

This test builds twice with different temporary paths and permissions.
It disables the Crossing, Firefly and Windpost startup scripts one at a
time in a temporary copy and updates the checksums. Verification must
reject each changed page.
