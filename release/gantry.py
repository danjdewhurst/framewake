"""Package the experimental Gantry terminal tool and its example runs."""

from pathlib import Path
import re
import sys

# Importing our sibling must leave the clean source tree untouched.
sys.dont_write_bytecode = True
import build

PACKAGE = "gantry-cli-experimental-linux-x86_64"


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
    def save(name, *args):
        with (package / name).open("xb") as stream:
            build.run("./yardcli", *args, cwd=package, stdout=stream, timeout=15)

    save("fall.gtry", "--record", "3")
    save("held.gscn", "--record-scene", "12", "3")
    save("win.gtry", "--retry", "fall.gtry", "4")
    save("delivered.gscn", "--retry", "held.gscn", "4")
    for name in ("fall.gtry", "held.gscn", "win.gtry"):
        if (package / name).read_bytes() != (Path("experiments/gantry/samples") / name).read_bytes():
            raise SystemExit(f"Recording differs from the checked sample: {name}")
    for name in ("fall.gtry", "win.gtry", "held.gscn", "delivered.gscn"):
        save(Path(name).with_suffix(".gobs"), "--observe", name)


def main():
    with build.release_tree(__doc__, ("bash", "ld.lld")) as (dest, compiler, commit, epoch, target):
        package = target / PACKAGE
        build.run("bash", "experiments/gantry/build.sh", "--headless", package, env=build.native_env())
        binary = package / "yardcli"
        build.run("strip", binary)
        check_binary(binary)
        examples(package)
        build.copy_notices(package, compiler)
        text = Path("release/gantry.md").read_text()
        (package / "README.md").write_text(f"{text}\nBuilt from `{commit}`.\n")
        bundle = PACKAGE + ".tar.gz"
        build.archive(package, target / bundle, epoch, executables={"yardcli"})
        build.publish(dest, target, (bundle,))


if __name__ == "__main__":
    main()
