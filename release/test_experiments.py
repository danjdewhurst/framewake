"""Check, lint and test the experiments against the current root packages.

The experiments sit outside the root workspace, so a root API change can
break them unnoticed. Copy every tracked experiment package and the root
packages it uses into one temporary workspace. Read the working tree, so
uncommitted edits to tracked files count. Discover packages from Git.
"""

from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# Every tracked package under experiments/ runs unless listed here.
EXCLUDED = {
    "experiments/controller3d": "reuses the root package name. It has no dependencies",
    "experiments/scene3d": "reuses the root package name. It has no dependencies",
    "experiments/math-probe": "needs a downloaded package. It uses no root package",
    "experiments/studio3d": "reuses Relay's package name. build.sh --check-evidence covers it",
    "experiments/studio3d/evidence": "needs studio3d. build.sh --check-evidence covers it",
}
# Checked and linted, but not tested.
UNTESTED = {
    "experiments/skyview/native": "links SDL2 and OpenGL. experiments/skyview/build.sh tests it",
}
# The build scripts of these packages add sources before compiling.
MESH_ADAPTER = "experiments/mesh3d/adapters/gantryart.blood"
# These write the shaders of both games into art.blood.
STAGES = {"signal": "signal/art.blood", "cinders": "experiments/cinders/art.blood"}


def blood(work, *args):
    print(f"== blood {args[0]}", flush=True)
    status = subprocess.run(["blood", *args], cwd=work, timeout=900).returncode
    if status:
        raise SystemExit(f"FAILED: blood {args[0]} on the experiment packages")


def discover():
    listed = subprocess.check_output(["git", "ls-files", "-z", "--", "*.blood"], cwd=ROOT, text=True)
    files = [PurePosixPath(name) for name in listed.split("\0") if name]
    packages = {}
    for file in files:
        if file.name == "package.blood":
            text = (ROOT / file).read_text(encoding="utf-8")
            name = re.search(r'^(?:Package \{)?\s*name: "([^"]+)"', text, re.M)[1]
            deps = re.findall(r'\bDep\s*\{\s*name: "([^"]+)"', text)
            packages[str(file.parent)] = (name, deps, [f for f in files if f.parent == file.parent])
    return packages


def main():
    packages = discover()
    for path in [*EXCLUDED, *UNTESTED]:
        if path not in packages:
            raise SystemExit(f"FAILED: {path} is no longer a package. Update the exclusions in {__file__}")
    chosen = {path for path in packages if path.startswith("experiments/")} - EXCLUDED.keys()
    named = {}
    for path in sorted(chosen):
        name = packages[path][0]
        if name in named:
            raise SystemExit(f"FAILED: {path} and {named[name]} both use the package name {name}")
        named[name] = path
    # Add just the root packages in use. Others may reuse an experiment's name.
    members = re.findall(r'"([^"]+)"', (ROOT / "workspace.blood").read_text().split("members:")[1])
    roots = {packages[path][0]: path for path in members}
    pending = list(named)
    while pending:
        for dep in packages[named[pending.pop()]][1]:
            if dep not in named:
                if dep not in roots:
                    raise SystemExit(f"FAILED: no package provides {dep}")
                named[dep] = roots[dep]
                pending.append(dep)

    with tempfile.TemporaryDirectory(prefix="framewake-experiments.") as temp:
        work = Path(temp) / "work"
        for name, path in named.items():
            (work / name).mkdir(parents=True)
            for file in packages[path][2]:
                # A member cannot pin the toolchain. The workspace pins it.
                text = (ROOT / file).read_text(encoding="utf-8")
                if file.name == "package.blood":
                    text = re.sub(r'^\s*toolchain: .*\n', '', text, flags=re.M)
                (work / name / file.name).write_text(text, encoding="utf-8")
        shutil.copy(ROOT / MESH_ADAPTER, work / "gantryart" / "mesh_frame.blood")
        for name, art in STAGES.items():
            subprocess.run(["bash", ROOT / "experiments" / name / "stage.sh", f"{temp}/{name}"], check=True, timeout=60)
            shutil.copy(f"{temp}/{name}/{art}", work / name)
        members = ", ".join(f'"{name}"' for name in named)
        (work / "workspace.blood").write_text(f'Workspace {{ toolchain: "0.0.25", members: [{members}] }}\n')
        (work / "blood-lint.json").write_text('{"affine":["fbx.Input","gantry.SceneIds","replay3d.Runs","skyhook.Runs"]}\n')

        for path, reason in EXCLUDED.items():
            print(f"Excluded {path}: {reason}")
        for path, reason in UNTESTED.items():
            print(f"Not tested {path}: {reason}")
        tested = [name for name, path in named.items() if path in chosen and path not in UNTESTED]
        blood(work, "check", "--all-errors")
        blood(work, "lint")
        blood(work, "test", *tested, "--engine", "native")
    print(f"{len(chosen)} experiment packages passed.")


if __name__ == "__main__":
    main()
