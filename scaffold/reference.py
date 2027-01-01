"""Independent test oracle for the source emitted by the Blood template builder."""

from pathlib import Path
import re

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


def generate(two_d=False):
    firefly = inventory("files.txt")
    firefly_code = populate("firefly", firefly)
    vendor = [(src, dest) for src, dest in firefly
              if dest.as_posix().startswith(("vendor/engine/", "vendor/draw/", "vendor/sound/", "vendor/desktop/"))]
    windpost_code = populate("windpost", vendor + inventory("windpost.txt"))
    minimal_code = populate("minimal", vendor + inventory("minimal.txt"))
    parts = [read_source(Path("scaffold/main.blood")), firefly_code, windpost_code, minimal_code]
    blank = [(src, dest) for src, dest in vendor if dest.as_posix().startswith(("vendor/engine/", "vendor/draw/"))]
    parts.append(populate("blank", blank + inventory("blank.txt")))
    parts.append(populate("studio", vendor + inventory("studio.txt")))
    if not two_d:
        engine = [(src, dest) for src, dest in firefly if dest.as_posix().startswith("vendor/engine/")]
        parts.append(populate("skyhook", engine + inventory("skyhook.txt")))
    return "\n".join(parts)
