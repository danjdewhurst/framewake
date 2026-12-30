"""Shared checks for trusted local Linux terminal kits."""

import gzip
import hashlib
import io
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

import build

COMMON = (
    "README.md", "LICENSE", "blood/LICENSE",
    "blood/THIRD-PARTY-NOTICES.md", "blood/UNICODE-LICENSE.txt",
)


def check_binary(binary):
    build.check_glibc(binary)
    header = build.output("readelf", "-hW", binary)
    if not re.search(r"Class:\s+ELF64", header) or not re.search(
            r"Machine:\s+Advanced Micro Devices X86-64", header):
        raise SystemExit("Expected a Linux x86-64 binary")
    dynamic = build.output("readelf", "-dW", binary)
    needed = set(re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic))
    if not needed or needed - {"libc.so.6", "libm.so.6"} or re.search(r"\((RUNPATH|RPATH)\)", dynamic):
        raise SystemExit(f"Unexpected library requirements or search paths: {needed}")


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def unpack_kit(output, root, package, binaries, samples, guide_path, label, *, verify_viewer=None):
    archive_name = package + ".tar.gz"
    downloads = (archive_name, "deck.html") if verify_viewer else (archive_name,)
    paths = list(output.iterdir())
    require({p.name for p in paths} == {"SHA256SUMS", *downloads}
            and all(p.is_file() and not p.is_symlink() for p in paths),
            "Expected only SHA256SUMS and " + ", ".join(downloads))
    contents = {name: (output / name).read_bytes() for name in downloads}
    checksum = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                       for name, data in contents.items())
    require((output / "SHA256SUMS").read_bytes() == checksum.encode(), "Invalid SHA256SUMS")

    # Only the fixed allowlist supplied by the verifier can name a local file.
    files = {f"{package}/{name}": name for name in (*COMMON, *binaries, *samples)}
    directories = {str(Path(name).parent) for name in files}
    remaining = directories.union(files)
    originals = {}
    payload = gzip.decompress(contents[archive_name])
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
        for member in archive:
            name = member.name
            require(name in remaining, f"Unexpected or repeated member: {name}")
            remaining.remove(name)
            if name in directories:
                require(member.isdir() and member.mode == 0o755, f"Invalid directory: {name}")
                continue
            local = files[name]
            mode = 0o755 if local in binaries else 0o644
            require(member.isfile() and member.mode == mode and member.size > 0,
                    f"Invalid file: {name}")
            with archive.extractfile(member) as stream:
                originals[local] = stream.read()
            (root / local).parent.mkdir(exist_ok=True)
            (root / local).write_bytes(originals[local])
            (root / local).chmod(mode)
        # A normal extractor stops at the first end marker. Do not look
        # past it for missing files or accept another archive after it.
        padding = payload[archive.offset:]
        require(len(padding) >= 1024 and len(padding) % 512 == 0 and not any(padding),
                "Invalid archive end marker or trailing data")
    require(not remaining, f"Missing members: {sorted(remaining)}")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).strip()
    guide = Path(guide_path).read_bytes() + b"\nBuilt from `" + head + b"`.\n"
    require(originals["README.md"] == guide, f"Wrong {label} guide or source revision")
    require(originals["LICENSE"] == Path("LICENSE").read_bytes(), "Wrong project license")
    compiler = shutil.which("blood")
    require(compiler, "Install Blood 0.0.25 to verify its notices")
    notices = Path(compiler).resolve().parent
    for name in ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"):
        require(originals["blood/" + name] == (notices / name).read_bytes(),
                f"Wrong Blood notice: {name}")
    for binary in binaries:
        check_binary(root / binary)
    if verify_viewer:
        verify_viewer(head.decode("ascii"), contents["deck.html"])
    return originals
