"""Build the offline downloads from a clean local commit."""

import argparse
from contextlib import contextmanager
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "framewake-linux-x86_64"
PAGES = ("framewake.html", "crossing.html", "tidewatch.html", "firefly.html", "windpost.html",
         "mote.html", "ledges.html", "motion.html")
PROGRAMS = {
    "framewake": None,  # The generator embeds the source tree before compilation.
    "skyhook": "skyhookcli.main",
    "firefly": "headless.main",
    "firefly-player": "play.main",
    "post": "post.main",
    "windpost-player": "postplay.main",
    "motion": "flight.terrain.main",
    "wake": "wake.main",
    "logbook": "logbook.main",
    "crossing-player": "player.main",
    "tidewatch-player": "tidewatch_player.main",
}


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def check_glibc(binary):
    info = output("readelf", "--version-info", binary)
    versions = re.findall(r"Name: GLIBC_(\S+)", info)
    # Reject nonnumeric requirements too, including GLIBC_ABI_DT_RELR.
    if not versions or any(not re.fullmatch(r"\d+(\.\d+)+", v)
                           or tuple(map(int, v.split("."))) > (2, 34) for v in versions):
        raise SystemExit(f"{binary} exceeds glibc 2.34 or has unknown requirements: {versions}")


def native_env():
    cc = str(Path("release/cc").resolve())
    return dict(os.environ, BLOOD_CPU="generic", BLOOD_CC=cc, BLOOD_RELEASE_CC=cc, BLOOD_DIRECT_LD="0")


def build_linux(package, compiler, commit, two_d):
    package.mkdir()
    env = native_env()
    for name, entry in PROGRAMS.items():
        if two_d and name == "skyhook":
            continue
        binary = package.parent / name
        if entry is None:
            profile = ["--2d"] if two_d else []
            run("blood", "run", "scaffoldbuild.main", "--release", "--", *profile, binary.resolve(), env=env)
        elif name == "skyhook":
            # Build the same standalone workspace that a developer receives.
            project = package.parent / "lift"
            run(package / "framewake", "new", project, "--template", "skyhook", timeout=15)
            run("blood", "build", entry, "--release", "-o", binary.resolve(), env=env, cwd=project)
        else:
            run("blood", "build", entry, "--release", "-o", binary, env=env)
        run("strip", binary)
        check_glibc(binary)
        binary.rename(package / name)

    def sample(name, *command):
        with (package / name).open("xb") as stream:
            run(*command, cwd=package, stdout=stream, timeout=15)

    run("./motion", "--record", "fall.fwmr", cwd=package, timeout=15)
    sample("harbour.json", "./wake", "demo")
    sample("fall.json", "./wake", "set", "harbour.json", "grace", "0")
    sample("jump.fw.json", "./wake", "pair", "fall.json", "harbour.json", "38")
    sample("climb.json", "./firefly", "--demo")
    # A neutral flight reaches the first lower thorn at boundary 144.
    with (package / "glide.json").open("x") as stream:
        print(json.dumps({"firefly": 1, "inputs": "." * 144}, separators=(",", ":")), file=stream)
    sample("thorn.png", "./firefly-player", "--resume", "glide.json", "143", "--boxes", "--png")
    sample("original.fwtm", "./post", "generate", "42")
    sample("repaired.fwtm", "./post", "paint", "original.fwtm", "9", "10", "1")
    sample("demo.keys", "./post", "demo")
    sample("dusk.wpap", "./framewake", "assets", "windpost", "pack", "dusk")
    sample("original.fwpr", "./post", "route", "original.fwtm", "demo.keys")
    sample("grace.fwpr", "./post", "tune", "original.fwpr", "grace", "5")
    sample("jump.png", "./post", "frame", "repaired.fwtm", "58")
    sample("gull-haven.json", "./logbook", "demo", "0")
    sample("default.twap", "./framewake", "assets", "tidewatch", "pack")
    sample("tidewatch.png", "./framewake", "assets", "tidewatch", "atlas", "default.twap")
    sample("gull-haven.png", "./logbook", "frame", "gull-haven.json", "2", "default.twap")
    sample("paddle.wav", "./framewake", "assets", "tidewatch", "effect", "default.twap", "0")

    source = f"https://github.com/danjdewhurst/framewake/blob/{commit}/"
    guide = Path("release/linux.md").read_text().replace("](../docs/", "](")
    if two_d:
        guide, heading, experiments = guide.partition("\n## Experimental 3D\n")
        if not heading or "\n## " in experiments:
            raise SystemExit("Expected Experimental 3D to be the final Linux guide section")
    (package / "README.md").write_text(guide + f"\n[Source revision {commit}]({source}README.md)\n")
    for name in ("compare.md", "draw-tiles.md", "edits.md", "movement.md", "recordings.md",
                 "sheets.md", "tile-archive.md", "tile-history.md", "tiles.md"):
        text = (Path("docs") / name).read_text().replace("](../", f"]({source}")
        (package / name).write_text(text)
    for name in ("resize-before.png", "resize-after.png", "ledges-contact.png", "ledges-phone.png", "ledges-retry.png"):
        shutil.copyfile(Path("docs") / name, package / name)
    copy_notices(package, compiler)


def copy_notices(package, compiler):
    shutil.copyfile("LICENSE", package / "LICENSE")
    (package / "blood").mkdir()
    for name in ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"):
        shutil.copyfile(compiler.parent / name, package / "blood" / name)


def record_far_lantern(generator, path):
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "pond"
        run(generator, "new", project, "--template", "minimal")
        game = project / "game/game.blood"
        source = game.read_text()
        for old, new in [("x: 280, y: 48", "x: 284, y: 48"),
                         ("DEMO_TICKS: u64 = 124", "DEMO_TICKS: u64 = 126")]:
            if source.count(old) != 1:
                raise SystemExit(f"Expected one occurrence of {old} in {game}")
            source = source.replace(old, new)
        game.write_text(source)
        demo = Path(tmp) / "demo"
        run("blood", "build", "demo.main", "--release", "-o", demo, cwd=project)
        with path.open("xb") as stream:
            run(demo, "--record", cwd=project, stdout=stream, timeout=15)


def archive(package, path, epoch, executables=PROGRAMS):
    def normalize(member):
        member.uid = member.gid = 0
        member.uname = member.gname = "root"
        member.mode = 0o755 if member.isdir() or Path(member.name).name in executables else 0o644
        member.mtime = epoch
        return member

    with path.open("xb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=epoch) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            tar.add(package, arcname=package.name, filter=normalize)


@contextmanager
def release_tree(description, extra_tools, *, allow_2d=False):
    """Build from a clean commit in an offline, temporary source tree."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("destination", metavar="NEW-DIRECTORY", type=Path)
    if allow_2d:
        parser.add_argument("--2d", dest="two_d", action="store_true",
                            help="omit the experimental 3D packages, templates and commands")
    args = parser.parse_args()
    two_d = allow_2d and args.two_d
    dest = args.destination.absolute()
    if os.path.lexists(dest):
        parser.error(f"destination already exists: {dest}")
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        parser.error("build on Linux x86-64")

    # Anchor paths before entering the archive. Keep any links and '..' in
    # lookup order so a missing directory cannot expose a different compiler.
    os.environ["PATH"] = os.pathsep.join(os.path.join(os.getcwd(), p) for p in os.get_exec_path())
    if os.getenv("TMPDIR"):
        os.environ["TMPDIR"] = os.path.realpath(os.environ["TMPDIR"], strict=True)
    os.chdir(ROOT)
    os.environ.update(LC_ALL="C", BLOOD_OFFLINE="1", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    # The generic native CPU flag also changes Blood's WebAssembly code generation.
    os.environ.pop("BLOOD_CPU", None)
    for tool in ("bash", "git", "tar", "blood", "clang", "strip", "readelf", *extra_tools):
        if not shutil.which(tool):
            parser.error(f"missing tool: {tool}")
    compiler = Path(shutil.which("blood")).resolve()
    if not re.match(r"blood 0\.0\.25(\s|$)", output("blood", "--version")):
        parser.error("use Blood 0.0.25")
    if output("git", "status", "--porcelain", "--untracked-files=normal"):
        parser.error("commit or set aside local changes first")
    commit, timestamp = output("git", "log", "-1", "--format=%H %ct").split()
    print(f"Building {commit}", flush=True)
    os.environ["SOURCE_DATE_EPOCH"] = timestamp

    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        # A new source path would otherwise leave a new workspace cache on every run.
        os.environ["XDG_CACHE_HOME"] = str(Path.cwd() / ".cache")
        profile = ["--2d"] if two_d else []
        run("bash", ROOT / "release/source.sh", *profile, commit, "source")
        os.chdir("source")
        target = Path("target")
        target.mkdir()
        try:
            yield dest, compiler, commit, int(timestamp), target, two_d
        finally:
            os.chdir(ROOT)


def publish(dest, target, downloads):
    with (target / "SHA256SUMS").open("x") as sums:
        for name in downloads:
            digest = hashlib.sha256((target / name).read_bytes()).hexdigest()
            print(f"{digest}  {name}", file=sums)

    # Reserve the directory only after a successful build. Recheck atomically.
    dest.mkdir()
    for name in (*downloads, "SHA256SUMS"):
        with (dest / name).open("xb") as stream:
            stream.write((target / name).read_bytes())


def main():
    with release_tree(__doc__, ("wasm-ld", "node"), allow_2d=True) as tree:
        dest, compiler, commit, epoch, target, two_d = tree
        os.environ["BLOOD_WASM_LD"] = shutil.which("wasm-ld")

        def build_page(entry, wasm, builder, *args):
            run("blood", "build", entry, "--target", "wasm32-unknown-unknown",
                "--emit", "cdylib", "--release", "-o", target / f"{wasm}.wasm")
            run("node", f"{builder}/build.mjs", *args)

        build_page("studio", "studio", "studio")
        build_page("tidewatch_web", "tidewatch", "tidewatch-web")
        build_page("firefly_web", "firefly", "starter/web")
        build_page("postweb", "windpost", "windpost/web")
        build_page("moteweb", "mote", "minimal/web")
        build_page("ledgeweb", "ledges", "ledges/web")

        package = target / PACKAGE
        build_linux(package, compiler, commit, two_d)
        build_page("motionweb", "motion", "motion/web", package / "fall.fwmr")
        bundle = PACKAGE + ".tar.gz"
        archive(package, target / bundle, epoch)
        evidence = "firefly-assist.json"
        run("python3", "starter/retry.py", "--save", target / evidence, "starter/assist.blood.example")
        recording = "far-lantern.mote"
        record_far_lantern(package / "framewake", target / recording)
        publish(dest, target, (*PAGES, bundle, evidence, recording))


if __name__ == "__main__":
    main()
