"""Build the offline downloads from a clean local commit."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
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

    run("./releasepack", "--samples", "--", commit, compiler.parent, "2d" if two_d else "full",
        cwd=package.parent)


def archive(package, path, epoch, executables=PROGRAMS):
    with path.open("xb") as stream:
        run("./releasepack", package.name, str(epoch), *executables, cwd=package.parent, stdout=stream)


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
        profile = ["--2d"] if two_d else []
        run("bash", ROOT / "release/source.sh", *profile, commit, "source")
        os.chdir("source")
        target = Path("target")
        target.mkdir()
        # Use the provisioned package cache, with a disposable compiler store.
        # Build from this commit and fail before starting any game builds.
        run("blood", "build", "releasepack.main", "--release", "--frozen",
            "--db", target.absolute() / "pack-db", "-o", target.absolute() / "releasepack",
            cwd="release/archive")
        # A new source path would otherwise leave a new workspace cache on every run.
        os.environ["XDG_CACHE_HOME"] = str(Path.cwd().parent / ".cache")
        try:
            yield dest, compiler, commit, int(timestamp), target, two_d
        finally:
            os.chdir(ROOT)


def publish(dest, target, downloads):
    run("./releasepack", "--publish", "--", dest, *downloads, cwd=target)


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
        with (target / evidence).open("xb") as stream:
            run("bash", "release/assist/build.sh", stdout=stream)
        publish(dest, target, (*PAGES, bundle, evidence, "far-lantern.mote"))


if __name__ == "__main__":
    main()
