"""Build or verify the standalone, standard-library deck converter."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

sys.dont_write_bytecode = True
import build


PACKAGE = "framewake-assets3d-experimental"
ARCHIVE = PACKAGE + ".tar.gz"
FILES = ("convert.py", "test_convert.py", "fixtures/beacon.glb", "fixtures/original.glb",
         "fixtures/visual.glb", "fixtures/trial.glb", "fixtures/grid.png", "fixtures/SHA256SUMS")


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def sources(commit):
    def blob(name):
        return subprocess.check_output(["git", "-C", build.ROOT, "cat-file", "blob", commit + ":" + name])

    files = {name: blob("experiments/assets3d/" + name) for name in FILES}
    files["LICENSE"] = blob("LICENSE")
    files["README.md"] = blob("release/assets3d.md") + f"\nBuilt from `{commit}`.\n".encode()
    return files


def assemble(target, files, epoch):
    package = target / PACKAGE
    (package / "fixtures").mkdir(parents=True)
    for name, data in files.items():
        (package / name).write_bytes(data)

    # Keep the independent converter kit buildable with just Python and Git.
    def normalize(member):
        member.uid = member.gid = 0
        member.uname = member.gname = "root"
        member.mode = 0o755 if member.isdir() else 0o644
        member.mtime = epoch
        return member

    with (target / ARCHIVE).open("xb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=epoch) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            tar.add(package, arcname=package.name, filter=normalize)


def verify(output, files, epoch, root):
    downloads = {ARCHIVE, "SHA256SUMS"}
    require({p.name for p in output.iterdir()} == downloads, "Unexpected download set")
    for name in downloads:
        path = output / name
        require(not path.is_symlink() and path.is_file(), f"Expected a regular file for {name}")
    require((output / ARCHIVE).stat().st_size < 1024*1024, "Unexpected download size")
    data = (output / ARCHIVE).read_bytes()
    manifest = f"{hashlib.sha256(data).hexdigest()}  {ARCHIVE}\n".encode()
    require((output / "SHA256SUMS").read_bytes() == manifest, "Checksum mismatch")

    # Check all paths and contents before executing any extracted Python.
    # A verifier must not accept a second tar after an early end marker.
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as compressed:
        payload = compressed.read(1024*1024)
    require(len(payload) < 1024*1024, "Unexpected converter archive size")
    directories = {PACKAGE, PACKAGE + "/fixtures"}
    remaining = {PACKAGE + "/" + name: contents for name, contents in files.items()}
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
        for item in archive:
            require(item.uid == item.gid == 0 and item.mtime == epoch, "Unexpected member metadata")
            if item.name in directories:
                require(item.isdir() and item.mode == 0o755, "Invalid directory")
                directories.remove(item.name)
                continue
            expected = remaining.pop(item.name, None)
            require(expected is not None and item.type == tarfile.REGTYPE and
                    item.size == len(expected) and item.mode == 0o644,
                    f"Unexpected archive member {item.name}")
            with archive.extractfile(item) as stream:
                contents = stream.read()
            require(contents == expected, f"Changed source or guide in {item.name}")
            path = root / item.name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)
        end = payload[archive.offset:]
        require(len(end) >= 1024 and len(end) % 512 == 0 and not any(end), "Invalid archive end")
    require(not directories and not remaining, "Missing archive members")
    exercise(root / PACKAGE)


def exercise(package):
    def run(*args):
        return subprocess.check_output([sys.executable, "-E", "-B", "-S", *args], cwd=package,
                                       env={"PATH": "", "TMPDIR": str(package.parent)}, timeout=60)

    source = "fixtures/beacon.glb"
    report = run("convert.py", "check", source)
    require(report == run("convert.py", "build", source, "light.pack"), "Different build report")
    pack = (package / "light.pack").read_bytes()
    info = json.loads(report)
    require(info["pack"] == {"bytes": len(pack), "sha256": hashlib.sha256(pack).hexdigest()}
            and len(pack) == 18156 and info["collision"]["id"] == 190
            and info["collision"]["max"][1] == 0, "Wrong lighthouse pack")
    require(not run("convert.py", source, "legacy.pack") and
            (package / "legacy.pack").read_bytes() == pack, "Legacy invocation changed")
    print(run("test_convert.py").decode().strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "verify"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    output = args.directory.absolute()
    os.environ.update(GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    git = ("git", "-C", build.ROOT)
    if args.command == "build":
        require(not os.path.lexists(output), "Destination already exists")
        require(not build.output(*git, "status", "--porcelain"), "Use a clean checkout")
    commit, timestamp = build.output(*git, "log", "-1", "--format=%H %ct").split()
    print(f"{args.command} {PACKAGE} from {commit}", flush=True)
    files = sources(commit)
    epoch = int(timestamp)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).absolute()
        if args.command == "build":
            assemble(root, files, epoch)
            data = (root / ARCHIVE).read_bytes()
            output.mkdir()
            with (output / ARCHIVE).open("xb") as stream:
                stream.write(data)
            with (output / "SHA256SUMS").open("x") as sums:
                print(f"{hashlib.sha256(data).hexdigest()}  {ARCHIVE}", file=sums)
        else:
            verify(output, files, epoch, root)


if __name__ == "__main__":
    main()
