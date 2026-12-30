"""Compare the Blood packer with the original Linux release format."""

import gzip
import io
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

    link = kit / "alias"
    link.symlink_to("tool")
    pack(reject=True)
    link.unlink()
    invalid = kit / "\udcff"
    invalid.touch()
    pack(reject=True)


with tempfile.TemporaryDirectory() as tmp:
    check(Path(tmp).resolve())
