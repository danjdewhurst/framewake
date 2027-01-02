"""Run the 2D native test matrix on the commit used for a release."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
# These have their own workspaces. Neither their contents nor the experimental
# 3D members of the main workspace need to build to release the 2D engine.
SEPARATE = {"experiments", "reload", "site", "release/archive", "release/compat", "release/checks"}
ASSIST = "release/assist"
THREE_D = {"camera3d", "controller3d", "effects3d", "geometry3d", "renderer3d", "scene3d", "stage3d",
           "scenery3d", "scenery3d/tool", "scenery3d/probe", "lighting3d",
           "gltf3d", "gltf3d/publish", "rig3d", "rig3d/tool", "rig3d/probe",
           "particles3d", "particles3d/draw", "regions3d", "layout3d"}
SDL = "desktop.SDL2 lifetimes, events, software scaling and buffered audio"


def output(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, text=True, timeout=120)


def check_modules(commit, source):
    # Inspect Git independently of both workspace manifests. Otherwise a new
    # package left out of workspace_2d.in can silently lose all its tests.
    paths = output("git", "ls-tree", "-rz", "--name-only", commit).split("\0")
    expected = {p.removesuffix("/package.blood") for p in paths if p.endswith("/package.blood")
                and not any(p.startswith(d + "/") for d in SEPARATE)} - THREE_D
    # The recorder replaces game/rule.blood in a temporary workspace. Only
    # this package is separate. A new package below it still needs review.
    if ASSIST not in expected:
        raise SystemExit("Missing Firefly assist package")
    expected.remove(ASSIST)
    mapped = json.loads(output("blood", "map", "--json", "--limit", "10000", cwd=source))
    actual = {m["name"] for m in mapped["modules"]}
    if mapped["skipped"] or not expected or actual != expected:
        raise SystemExit(f"Incomplete 2D workspace. Missing {sorted(expected - actual)}, "
                         f"unexpected {sorted(actual - expected)}, skipped {mapped['skipped']}")
    print(f"{len(actual)} packages in the 2D workspace", flush=True)


def inventory(report, mode):
    listing = mode == "list"
    release = mode in ("release", "guard")
    engine = "release" if release else "native"
    choices = report["choices"]
    n = len(choices)
    failures = []
    tests = set()
    for test in choices:
        tests.add((test["id"], test["name"], test["cone"], test["first"], test["cases"]))
        obs = test["observation"]
        if (test["engine"] != engine or test["cached"] or test["refusal"] or
                (not listing and (not obs or obs["engine"] != engine or obs["stop"] != "Complete"
                                  or obs["ran"] != test["cases"] or obs["budget_reached"]))):
            failures.append(f"{test['name']}: {test['refusal'] or str(obs)[:800]}")
    if failures:
        raise SystemExit(f"{mode}: {len(failures)} incomplete tests\n" + "\n".join(failures[:5]))
    if len(tests) != n or not any(test["name"] == SDL for test in choices):
        raise SystemExit(f"{mode}: duplicate tests or missing SDL2 test")
    expected = {
        "ok": True, "exit_code": 0, "scope": "Workspace", "target": "x86_64-unknown-linux-gnu",
        "evaluated": report["head"], "listing": listing, "release": release,
        "guard": "on" if mode == "guard" else "off", "requested_engine": "auto" if listing else engine,
        "cached": 0, "failed": 0, "skipped": 0, "omitted": 0, "refused": 0,
        "picked": n, "listed": n if listing else 0, "executed": 0 if listing else n,
        "passed": 0 if listing else n,
    }
    for key, value in expected.items():
        if report[key] != value:
            raise SystemExit(f"{mode}: expected {key}={value}, got {report[key]}")
    return report["head"], report["compiler_hash"], tests


def run_matrix(source):
    for mode, options in (("list", ["--list"]), ("dev", ["--engine", "native", "--dev"]),
                          ("release", ["--engine", "native", "--release"]),
                          ("guard", ["--engine", "native", "--release", "--guard"])):
        args = ["blood", "test", "--json", *options]
        print(*args, flush=True)
        result = subprocess.run(args, cwd=source, stdout=subprocess.PIPE, timeout=900)
        try:
            report = json.loads(result.stdout)
            current = inventory(report, mode)
        except (ValueError, KeyError, TypeError) as error:
            raise SystemExit(f"{mode}: invalid test report ({error})\n"
                             + result.stdout[:800].decode(errors="replace")) from error
        result.check_returncode()
        if mode == "list":
            planned = current
            print(f"Listed {len(planned[2])} tests", flush=True)
        elif current != planned:
            raise SystemExit(f"{mode}: tests, sources or compiler changed since listing")
        else:
            print(f"{mode}: {report['passed']} passed, including SDL2", flush=True)


def main():
    inventory_only = sys.argv[1:] == ["--inventory"]
    if len(sys.argv) != 1 and not inventory_only:
        raise SystemExit("usage: python3 -IB release/test_workspace.py [--inventory]")
    os.environ.update(BLOOD_OFFLINE="1", BLOOD_NO_VERDICT_CACHE="1",
                      GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    os.environ.pop("BLOOD_OBJ_CACHE", None)
    # Blood 0.0.25 rejects --engine on --list but honours this VM override.
    os.environ.pop("BLOOD_TEST_VM", None)
    if output("git", "status", "--porcelain", "--untracked-files=normal"):
        raise SystemExit("Commit changes before testing the release workspace")
    commit = output("git", "rev-parse", "HEAD").strip()
    version = output("blood", "--version").strip()
    if version.split()[:2] != ["blood", "0.0.25"]:
        raise SystemExit(f"Expected Blood 0.0.25, found {version}")
    print(commit, version, flush=True)
    with tempfile.TemporaryDirectory(prefix="framewake-2d-") as work:
        os.environ.update(XDG_CACHE_HOME=work, TMPDIR=work)
        source = Path(work) / "src"
        subprocess.run(["bash", "release/source.sh", "--2d", commit, source], cwd=ROOT,
                       timeout=120, check=True)
        check_modules(commit, source)
        if inventory_only:
            return
        print("Testing the Firefly assist with its own movement rule", flush=True)
        subprocess.run(["bash", f"{ASSIST}/build.sh", "--check"], cwd=source, timeout=960, check=True)
        for operation in ("check", "lint"):
            subprocess.run(["blood", operation], cwd=source, timeout=300, check=True)
        run_matrix(source)


if __name__ == "__main__":
    main()
