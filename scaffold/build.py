"""Build a native Framewake CLI from the explicit UTF-8 source inventory."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def safe_path(name):
    for part in name.split("/"):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", part) or part.endswith("."):
            raise ValueError(f"unsafe manifest path: {name}")
        if re.match(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)", part):
            raise ValueError(f"reserved manifest path: {name}")
    return Path(name)


def read_source(path):
    source = ROOT / path
    if not source.is_file() or source.resolve() != source:
        raise ValueError(f"missing or unsafe source: {path}")
    return source.read_bytes().decode("utf-8")


def literal(text):
    return '"' + (text.replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$")
                  .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")) + '"'


def inventory(name):
    entries = []
    for line in read_source(Path("scaffold") / name).splitlines():
        source, dest = map(safe_path, line.split())
        entries.append((source, dest))
    if not entries:
        raise ValueError("empty source manifest")
    return entries


def populate(template, entries):
    files = {}
    directories = set()
    spellings = {}
    for source, dest in entries:
        # Detect aliases and file/directory conflicts before compiling on any host.
        for path in [dest, *dest.parents]:
            name = path.as_posix()
            if spellings.setdefault(name.lower(), name) != name:
                raise ValueError(f"destination case collision: {dest}")
        if dest in files or dest in directories or files.keys() & set(dest.parents):
            raise ValueError(f"destination collision: {dest}")
        files[dest] = read_source(source)
        directories.update(dest.parents)

    lines = [f"priv fn populate_{template}(root: str) "
             "needs { std.sys.Fs } fails { std.sys.IoError } {"]
    for folder in sorted(directories - {Path(".")}):
        lines.append(f'    std.sys.Fs.create_dir_mode("$root/{folder.as_posix()}", 448u32)?')
    for dest, text in files.items():
        lines.append(f'    write_new("$root/{dest.as_posix()}", {literal(text)})?')
    return "\n".join([*lines, "}", ""])


def generate():
    firefly = inventory("files.txt")
    firefly_code = populate("firefly", firefly)
    vendor = [(src, dest) for src, dest in firefly
              if dest.as_posix().startswith(("vendor/engine/", "vendor/draw/", "vendor/sound/", "vendor/desktop/"))]
    windpost_code = populate("windpost", vendor + inventory("windpost.txt"))
    minimal_code = populate("minimal", vendor + inventory("minimal.txt"))
    return "\n".join([read_source(Path("scaffold/main.blood")), firefly_code, windpost_code, minimal_code])


def build(output, verify):
    main = generate()
    with tempfile.TemporaryDirectory() as tmp:
        # Blood keys cache entries by workspace path and rejects caches inside it.
        workspace = Path(tmp) / "workspace"
        env = dict(os.environ, XDG_CACHE_HOME=str(Path(tmp) / "cache"))
        package = workspace / "cli"
        package.mkdir(parents=True)
        (workspace / "workspace.blood").write_text(
            'Workspace { toolchain: "0.0.25", members: ["cli"] }\n', encoding="utf-8")
        (package / "package.blood").write_text(
            'Package { name: "scaffold", entry: "scaffold.main", caps: [.Env, .Fs, .Stdio] }\n',
            encoding="utf-8")
        (package / "main.blood").write_text(main, encoding="utf-8")
        if verify:
            (package / "main_tests.blood").write_text(
                read_source(Path("scaffold/main_tests.blood")), encoding="utf-8")
            for args in (["check"], ["lint"], ["test", "--engine", "native"],
                         ["test", "--engine", "native", "--release", "--guard"]):
                subprocess.run(["blood", *args], cwd=workspace, env=env, check=True, timeout=180)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent.resolve()) as stage:
            binary = Path(stage) / output.name
            subprocess.run(["blood", "build", "scaffold.main", "--release", "-o", binary],
                           cwd=workspace, env=env, check=True, timeout=180)
            binary.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify", action="store_true", help="also check, lint and run native tests")
    args = parser.parse_args()
    os.environ["BLOOD_OFFLINE"] = "1"
    # Compilation runs in a temporary workspace. Anchor relative PATH entries
    # at the caller and preserve any symlinks before '..'.
    os.environ["PATH"] = os.pathsep.join(os.path.join(os.getcwd(), p) for p in os.get_exec_path())
    try:
        build(args.output, args.verify)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"framewake build: {error}\n")
