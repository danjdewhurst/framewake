"""Package the experimental Gantry terminal tools and their example runs."""

from pathlib import Path
import re
import sys

# Importing our sibling must leave the clean source tree untouched.
sys.dont_write_bytecode = True
import build

PACKAGE = "gantry-cli-experimental-linux-x86_64"
TOOLS = ("yardcli", "deckcli")


def check_binary(binary):
    build.check_glibc(binary)
    header = build.output("readelf", "-hW", binary)
    if not re.search(r"Class:\s+ELF64", header) or not re.search(
            r"Machine:\s+Advanced Micro Devices X86-64", header):
        raise SystemExit("Expected a Linux x86-64 binary")
    dynamic = build.output("readelf", "-dW", binary)
    needed = set(re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic))
    if not needed or needed - {"libc.so.6", "libm.so.6"} or re.search(r"\((RUNPATH|RPATH)\)", dynamic):
        raise SystemExit(f"Unexpected Gantry library requirements or search paths: {needed}")


def examples(package):
    def save(name, *args, tool="yardcli"):
        with (package / name).open("xb") as stream:
            build.run("./" + tool, *args, cwd=package, stdout=stream, timeout=15)

    save("fall.gtry", "--record", "3")
    save("held.gscn", "--record-scene", "12", "3")
    save("win.gtry", "--retry", "fall.gtry", "4")
    save("delivered.gscn", "--retry", "held.gscn", "4")
    for name in ("fall.gtry", "held.gscn", "win.gtry"):
        if (package / name).read_bytes() != (Path("experiments/gantry/samples") / name).read_bytes():
            raise SystemExit(f"Recording differs from the checked sample: {name}")
    save("original.gscn", "--record", "original.pack", tool="deckcli")
    save("trial.gscn", "--revise", "original.gscn", "trial.pack", tool="deckcli")
    save("early.gtry", "--move-jump", "fall.gtry", "36", "35")
    save("held-early.gscn", "--move-jump", "held.gscn", "36", "35")
    save("landing.gscn", "--move-jump", "trial.gscn", "0", "1")
    save("catch.gscn", "--edit", "fall.gtry", "32", "shift-cm", "2", "-150", "-50", "0")
    # Walk in +X from input 32 through 49. Keep the late jump at input 36.
    with (package / "to-deck2.bin").open("xb") as stream:
        stream.write(b"\x01" * 4 + b"\x11" + b"\x01" * 13)
    save("touchdown.gscn", "--drive", "catch.gscn", "32", "to-deck2.bin")
    # Without the press the courier still lands on deck 2 at 50.
    with (package / "forward.bin").open("xb") as stream:
        stream.write(b"\x01" * 18)
    save("no-jump.gscn", "--drive", "catch.gscn", "32", "forward.bin")
    save("edge.fjmp", "--study", "59", "original.pack", "trial.pack", "--later", tool="deckcli")
    for recording in sorted(package.iterdir()):
        if recording.suffix in (".gtry", ".gscn"):
            save(recording.with_suffix(".gobs").name, "--observe", recording.name)


def main():
    with build.release_tree(__doc__, ("bash", "sha256sum")) as (dest, compiler, commit, epoch, target):
        output = target / "tools"
        build.run("bash", "experiments/deckjump/build.sh", "--headless", output, env=build.native_env())
        package = target / PACKAGE
        package.mkdir()
        for name in (*TOOLS, "original.pack", "visual.pack", "trial.pack"):
            (output / name).rename(package / name)
        for name in TOOLS:
            binary = package / name
            build.run("strip", binary)
            check_binary(binary)
        examples(package)
        build.copy_notices(package, compiler)
        text = Path("release/gantry.md").read_text()
        (package / "README.md").write_text(f"{text}\nBuilt from `{commit}`.\n")
        bundle = PACKAGE + ".tar.gz"
        build.archive(package, target / bundle, epoch, executables=TOOLS)
        build.publish(dest, target, (bundle,))


if __name__ == "__main__":
    main()
