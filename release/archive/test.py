"""Check release packing, publication and sample failures with an empty PATH."""

import gzip
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

EPOCH = 16909060


def reference(package):
    def normalize(member):
        member.uid = member.gid = 0
        member.uname = member.gname = "root"
        member.mode = 0o755 if member.isdir() or Path(member.name).name == "tool" else 0o644
        member.mtime = EPOCH
        return member

    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        archive.add(package, arcname=package.name, filter=normalize)
    return stream.getvalue()


def check(root):
    exe = root / "releasepack"
    subprocess.run(["blood", "build", "releasepack.main", "--release", "--frozen", "-o", exe],
                   cwd=Path(__file__).resolve().parent, check=True, timeout=180)

    def pack(*, reject=False):
        # The finished executable needs no Python, tar, gzip or compiler.
        result = subprocess.run([exe, "kit", str(EPOCH), "tool"], env={"PATH": ""},
                                capture_output=True, cwd=root, timeout=10)
        if reject:
            if not result.returncode or result.stdout:
                raise SystemExit("Expected rejection without archive bytes")
        else:
            result.check_returncode()
        return result.stdout

    kit = root / "kit"
    (kit / "empty").mkdir(parents=True)
    (kit / "sub folder").mkdir()
    (kit / "tool").write_bytes(bytes(range(256)) * 40)
    (kit / "sub folder/tool").write_bytes(b"")
    for size in (513, 512, 511):
        (kit / str(size)).write_bytes(b"a" * size)

    packed = pack()
    if packed[:10] != bytes.fromhex("1f8b08000403020102ff"):
        raise SystemExit("Unexpected portable gzip header")
    if gzip.decompress(packed) != reference(kit):
        raise SystemExit("USTAR bytes differ from the prior release format")
    (kit / "511").chmod(0o755)
    (kit / "tool").chmod(0o600)
    if pack() != packed:
        raise SystemExit("File permissions changed the release")

    named = root / "--publish"
    named.mkdir()
    result = subprocess.run([exe, named.name, str(EPOCH)], env={"PATH": ""}, cwd=root,
                            capture_output=True, timeout=10, check=True)
    if gzip.decompress(result.stdout) != reference(named):
        raise SystemExit("An archive root named after a command changed the output")

    link = kit / "alias"
    link.symlink_to("tool")
    pack(reject=True)
    link.unlink()
    invalid = kit / "\udcff"
    invalid.touch()
    pack(reject=True)


def check_publish(root):
    exe = root / "releasepack"

    def run(dest, *names, reject=False):
        result = subprocess.run([exe, "--publish", "--", dest, *names], env={"PATH": ""}, cwd=root,
                                capture_output=True, timeout=10)
        if result.stdout:
            raise SystemExit("Unexpected publication output")
        if reject:
            if not result.returncode:
                raise SystemExit("Unexpected publication")
        else:
            result.check_returncode()

    files = {"z.html": b"<title>Game</title>", "a kit": bytes(range(256)), "empty": b""}
    for name, data in files.items():
        (root / name).write_bytes(data)
    (root / "alias").symlink_to("z.html")
    (root / "SHA256SUMS").touch()
    (root / "a\nb").touch()
    (root / "\ufffd").touch()
    for bad in ("no-file", "alias", "kit", "z.html", "SHA256SUMS", "../file", "a\nb", b"\xff"):
        run("unused", "z.html", bad, reject=True)
        if (root / "unused").exists():
            raise SystemExit("An invalid input reserved the destination")
    run("unused", reject=True)
    run("missing-parent/output", *files, reject=True)
    if (root / "unused").exists() or (root / "missing-parent").exists():
        raise SystemExit("Created an empty set or a missing parent")
    (root / "occupied").mkdir()
    run("occupied", *files, reject=True)
    (root / "link").symlink_to("absent")
    run("link", *files, reject=True)
    if ((root / "absent").exists() or not (root / "link").is_symlink()
            or list((root / "occupied").iterdir())):
        raise SystemExit("Touched an existing destination")

    manifest = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in files.items())
    for dest in ("new downloads", b"raw-\xff", "raw-\ufffd"):
        out = root / os.fsdecode(dest)
        run(dest, *files)
        run(dest, "z.html", reject=True)
        if {p.name: p.read_bytes() for p in out.iterdir()} != {**files, "SHA256SUMS": manifest.encode()}:
            raise SystemExit("Files, names or manifest order changed")


def check_samples(root):
    # Motion supplies a file. Wake supplies bytes on stdout. Reject partial
    # or missing samples before the packer can proceed to the next command.
    kit = root / "framewake-linux-x86_64"
    kit.mkdir()
    motion = kit / "motion"
    wake = kit / "wake"
    flight = kit / "fall.fwmr"
    output = kit / "harbour.json"

    def refuse(profile="2d"):
        result = subprocess.run([root / "releasepack", "--downloads", "--", "a" * 40, "1", ".", profile, "out"],
                                env={"PATH": ""}, cwd=root, capture_output=True, timeout=10)
        if not result.returncode or result.stdout:
            raise SystemExit("Expected failure during private sample staging")

    motion.write_text('#!/bin/sh\nprintf jump > "$2"\n')
    motion.chmod(0o755)
    refuse("unknown")
    if flight.exists():
        raise SystemExit("Ran programs before checking the requested profile")
    for script in ("printf short; exit 1", "exit 0"):
        wake.write_text("#!/bin/sh\n" + script + "\n")
        wake.chmod(0o755)
        refuse()
        if flight.read_bytes() != b"jump" or output.exists():
            raise SystemExit("A missing or failed command supplied sample bytes")
        flight.unlink()
    # The first command must succeed before a later process can fail.
    wake.write_text("""#!/bin/sh
if [ "$#" = 1 ] && [ "$1" = demo ]; then printf harbour; exit 0; fi
printf '%s\\n' "$@" > attempted
exit 1
""")
    refuse()
    if (output.read_bytes() != b"harbour" or (kit / "fall.json").exists()
            or (kit / "attempted").read_bytes() != b"set\nharbour.json\ngrace\n0\n"):
        raise SystemExit("Did not stop at the failed follow-up command")
    flight.unlink()
    (kit / "attempted").unlink()
    output.write_bytes(b"keep")
    refuse()
    if output.read_bytes() != b"keep" or (kit / "attempted").exists():
        raise SystemExit("Overwrote a sample")


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    check(root)
    check_publish(root)
    check_samples(root)
