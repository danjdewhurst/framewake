"""Print the supported Blood surface or compare two prepared consumer workspaces."""

import argparse
from collections import Counter
from difflib import unified_diff
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PACKAGES = ("engine", "draw", "sound", "assets", "desktop")
# Map omits fields, variants, service methods and defaults. Use show for
# those declarations. A layer's implementation is code, like a function.
WITH_SOURCE = {"struct", "enum", "service", "bundle", "const"}
SIGNATURE_ONLY = {"fn", "impl", "layer"}
ADDITIONS = {
    "framewake.Clock.advance_hz":
        "pub fn Clock.advance_hz(mut clock: Clock, elapsed_ns: u64, hz: u16, limit: u64) -> u64",
    "framewake.Replay.can_record":
        "pub fn Replay.can_record<I: Copy, S>(r: Replay<I, S>, tick: u64) -> bool",
}


def inventory(root):
    def blood(*args):
        result = subprocess.run(["blood", *args, "--json"], cwd=root, stdout=subprocess.PIPE,
                                env=dict(os.environ, BLOOD_OFFLINE="1"), timeout=120)
        if result.returncode:
            # The compiler reports a refused workspace on stdout in JSON mode.
            raise SystemExit(f"blood {args[0]} failed in {root}: {result.stdout.decode(errors='replace')}")
        return json.loads(result.stdout)

    # Blood 0.0.25 also exports declarations with no visibility keyword.
    paths = [word for package in PACKAGES for word in ("--in", package)]
    outline = blood("map", "--sig", "--limit", "10000", *paths)
    if outline["skipped"]:
        raise SystemExit("The Blood API map is incomplete")
    records = {}
    sources = set()
    for row in outline["sigs"]:
        name, kind = row["name"], row["kind"]
        if (name in records or row["visibility"] != "pub" or row["module"] not in PACKAGES
                or kind not in WITH_SOURCE | SIGNATURE_ONLY):
            raise SystemExit(f"Unexpected API entry: {name} ({kind})")
        records[name] = (kind, row["sig"])
        if kind in WITH_SOURCE:
            sources.add(name)
    if not sources:
        raise SystemExit("The Blood API map is empty")
    result = blood("show", *sorted(sources))
    if not result["ok"] or result["count"] != len(sources):
        raise SystemExit("Incomplete declarations from blood show")
    for item in result["items"]:
        name = item["name"]
        if name not in sources or not item["text"]:
            raise SystemExit(f"Unexpected declaration from blood show: {name}")
        sources.remove(name)
        records[name] += (item["text"],)
    if sources:
        raise SystemExit(f"Missing declaration: {min(sources)}")

    for package in PACKAGES:
        text = (root / package / "package.blood").read_text(encoding="utf-8")
        # Compare capabilities, dependencies and FFI permissions even if
        # none of the declarations using them have changed.
        manifest = re.sub(r'^ *version: "[0-9]+\.[0-9]+\.[0-9]+" *\n', '', text, count=1, flags=re.M)
        records[f"package/{package}"] = ("package", manifest)
    return records


def render(records):
    for name, (kind, *details) in sorted(records.items()):
        yield f"[{kind}] {name}\n"
        for value in details:
            yield from (line + "\n" for line in value.splitlines())


def compare(old, current):
    counts = Counter(kind for kind, *_ in old.values())
    if counts["package"] != 5 or counts["impl"] != 34 or len(old) != 329:
        raise SystemExit("Expected the complete 0.38.0 inventory")
    allowed = {name: ("fn", sig) for name, sig in ADDITIONS.items()}
    if old.keys() & allowed.keys():
        raise SystemExit("Unexpected candidate additions in the 0.38.0 baseline")
    expected = old | allowed
    if current != expected:
        sys.stderr.writelines(unified_diff(list(render(expected)), list(render(current)),
                                          "0.38.0 plus reviewed additions", "current"))
        raise SystemExit("Unreviewed Blood API difference")
    print("0.38.0 API preserved: 290 declarations, 34 implementations and five manifests.")
    for name in sorted(allowed):
        print(f"Added {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path, nargs=2, metavar=("BASELINE", "CURRENT"))
    args = parser.parse_args()
    version = subprocess.check_output(["blood", "--version"], text=True, timeout=15)
    if not version.startswith("blood 0.0.25 "):
        parser.error("use Blood 0.0.25")
    if args.compare:
        compare(*(inventory(path) for path in args.compare))
    else:
        sys.stdout.writelines(render(inventory(Path(__file__).resolve().parents[1])))


if __name__ == "__main__":
    main()
