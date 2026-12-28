# Building the Framewake CLI

Install Blood 0.0.25 and Python 3.9 or later on the build machine. From the
repository root, run

```sh
python3 scaffold/build.py target/framewake
python3 scaffold/test.py
```

The build uses the Python standard library and the installed Blood toolchain.
It generates a temporary workspace, compiles a release executable and replaces
the output only after a successful build. Add `--verify` to run `blood check`,
`blood lint` and native tests in that workspace before compilation. The test
script does this automatically for a temporary binary. It also checks invalid
manifests and runs the executable with an empty search path in a separate
directory. Symlink tests require permission to create symbolic links.

Distribute the executable for its build platform. Project creation works
offline without Python, Blood or a Framewake checkout. To try it, put the
executable on your path and run

```sh
framewake new "My game"
cd "My game"
blood run headless.main --release
blood run play.main --release
```

Running the project needs Blood 0.0.25. See the generated README for desktop
requirements. Use a UTF-8 destination under an existing trusted parent. Keep
that parent stable during creation. The CLI creates a private directory
(mode 0700 on POSIX) and exclusively creates each file. It refuses existing
paths, including symlinks. If writing fails, inspect the incomplete directory
and retry with a fresh name. The CLI never removes a tree.

## Updating the embedded sources

Each line of [files.txt](files.txt) names one repository file and one project
path, separated by whitespace. Use relative paths with forward slashes. List
every production source, package manifest and starter file explicitly. Source
files must be regular UTF-8 files inside the checkout. The generator rejects
symlinks and conflicting output paths. It reads the listed working files,
including any edits to them. Build releases from a clean checkout.

The generated `populate` function is appended to [main.blood](main.blood).
Update the manifest when adding a source or changing a package layout. Run
the tests, then run both commands above from a newly generated project.
