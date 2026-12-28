"""Compare trusted Firefly movement rules offline. Native code is not sandboxed."""

import argparse
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
VERSION = "0.0.25"
RULE = Path("game/rule.blood")
FINISH = 1200
LIGHTS = 12
TARGETS = 3 * LIGHTS  # One light and at most two thorns per opening.
FILE_LIMIT = 65536


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path, limit=FILE_LIMIT):
    require(path.is_file() and not path.is_symlink(), f"expected a regular file at {path}")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f"{path} exceeds {limit} bytes")
    return data


def snapshot(project):
    # A generated game vendors its libraries. The checkout shares them with
    # other examples. Keep unrelated packages and all build products out.
    generated = (project / "workspace.blood").is_file()
    root = project if generated else project.parent
    vendor = project / "vendor" if generated else root
    manifest = read(root / "workspace.blood").decode()
    require(re.findall(r'toolchain\s*:\s*"([^"]+)"', manifest) == [VERSION],
            f"workspace must pin Blood {VERSION}")
    files = {}
    remaining = 4 * 1024 * 1024
    packages = [vendor / p for p in ("engine", "draw", "sound")]
    packages.extend(project / p for p in ("game", "scene", "headless"))
    for folder in packages:
        require(folder.resolve() == folder and f'"{folder.relative_to(root)}"' in manifest,
                f"missing or linked workspace member {folder}")
        with os.scandir(folder) as entries:
            for entry in entries:
                if (entry.name.startswith(".") or not entry.name.endswith(".blood")
                        or entry.name.endswith("_tests.blood")):
                    continue
                require(len(files) < 256, "too many source files")
                data = read(Path(entry.path), min(remaining, 1024 * 1024))
                remaining -= len(data)
                files[Path(folder.name, entry.name)] = data
        require(Path(folder.name, "package.blood") in files, f"missing package in {folder}")
    require(RULE in files, f"missing {RULE}")
    members = json.dumps([p.name for p in packages])
    files[Path("workspace.blood")] = (
        f'Workspace {{ toolchain: "{VERSION}", members: {members} }}\n'.encode())
    return files


def run(directory, *args, timeout=10, limit=4 * 1024 * 1024):
    # Drain both pipes while the command runs. A compiler can spawn a linker
    # that still holds a pipe open after the parent exits.
    env = dict(os.environ, BLOOD_OFFLINE="1", TMPDIR=str(directory))
    env["PATH"] = os.pathsep.join(os.path.join(os.getcwd(), p) for p in os.get_exec_path())
    deadline = time.monotonic() + timeout
    with selectors.DefaultSelector() as pipes, subprocess.Popen(
            args, cwd=directory, env=env, start_new_session=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        out, err = bytearray(), bytearray()
        pipes.register(process.stdout, selectors.EVENT_READ, out)
        pipes.register(process.stderr, selectors.EVENT_READ, err)
        try:
            while pipes.get_map():
                left = deadline - time.monotonic()
                if left <= 0:
                    raise subprocess.TimeoutExpired(args, timeout)
                for key, _ in pipes.select(left):
                    block = os.read(key.fd, 65536)
                    if not block:
                        pipes.unregister(key.fileobj)
                    key.data.extend(block)
                    require(len(out) + len(err) <= limit, f"{args[0]} exceeded output limit")
            code = process.wait(deadline - time.monotonic())
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise
    if code:
        diagnostic = (err or out)[:2048].decode(errors="replace").strip()
        raise ValueError(f"{args[0]} exited {code} {diagnostic}")
    return bytes(out)


def build(folder, sources):
    for path, data in sources.items():
        (folder / path).parent.mkdir(exist_ok=True)
        (folder / path).write_bytes(data)
    version = run(folder, "blood", "--version", limit=4096).split()
    require(version[:2] == [b"blood", VERSION.encode()], f"expected Blood {VERSION}")
    run(folder, "blood", "build", "headless.main", "--release", "-o", "retry", timeout=180)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def decode(data):
    try:
        return json.loads(data.decode(), object_pairs_hook=unique)
    except RecursionError as error:
        raise ValueError("excessive JSON nesting") from error


def fields(obj, keys):
    require(isinstance(obj, dict) and obj.keys() == set(keys.split()), f"expected fields {keys}")


def number(value):
    require(type(value) is int, "expected integer")
    return value


def flight(obj):
    fields(obj, "firefly inputs")
    inputs = obj["inputs"]
    require(number(obj["firefly"]) == 1 and isinstance(inputs, str)
            and 0 < len(inputs) <= FINISH and re.fullmatch("[.UDB]+", inputs), "invalid flight")
    return inputs


def vector(obj):
    fields(obj, "x y")
    for value in obj.values():
        require(-2**31 <= number(value) < 2**31, "invalid vector")


def actor(obj, kinds):
    fields(obj, "kind position size")
    require(obj["kind"] in kinds, "unexpected actor")
    vector(obj["position"])
    vector(obj["size"])


def events(records):
    require(isinstance(records, list) and len(records) <= 2 * TARGETS + 1, "invalid events")
    contact = None
    for index, event in enumerate(records):
        fields(event, "kind target")
        kind, target = event["kind"], event["target"]
        if kind == "win":
            require(target is None and index == len(records) - 1, "invalid win")
            continue
        require(kind in ("contact", "pickup", "loss"), "unknown event")
        fields(target, "index actor motion")
        require(1 <= number(target["index"]) <= TARGETS, "invalid target index")
        actor(target["actor"], ("light", "thorn"))
        vector(target["motion"])
        if contact is None:
            require(kind == "contact", "missing contact")
            contact = target
        else:
            response = "pickup" if contact["actor"]["kind"] == "light" else "loss"
            require(kind == response and contact == target, "inconsistent contact response")
            contact = None
    require(contact is None, "missing contact response")
    return [event["kind"] for event in records]


def validate(data, inputs, fork, baseline=None):
    report = decode(data)
    fields(report, "retry course flight fork end ticks")
    require(number(report["retry"]) == number(report["course"]) == 1, "wrong report version")
    require(flight(report["flight"]) == inputs, "changed recording")
    require(number(report["fork"]) == fork and 0 <= fork < len(inputs), "invalid fork")
    ticks, end = report["ticks"], number(report["end"])
    require(isinstance(ticks, list) and fork < end == len(ticks) <= len(inputs), "invalid end")
    require(baseline is not None or end == len(inputs), "short baseline")
    score = 0
    for i, tick in enumerate(ticks):
        fields(tick, "result tick boundary input before after requested resolved score status events")
        require(tick["result"] == "ready" and number(tick["tick"]) == i
                and number(tick["boundary"]) == i + 1, f"invalid trace at tick {i}")
        buttons = tick["input"]
        fields(buttons, "up down")
        require(buttons["up"] is (inputs[i] in "UB") and buttons["down"] is (inputs[i] in "DB"),
                f"changed input at tick {i}")
        before, after = tick["before"], tick["after"]
        actor(before, ("firefly",))
        actor(after, ("firefly",))
        vector(tick["requested"])
        vector(tick["resolved"])
        require(not i or before == ticks[i - 1]["after"], f"broken continuity at tick {i}")
        require(before["size"] == after["size"] and all(
            after["position"][k] - before["position"][k] == tick["resolved"][k] for k in "xy"),
            f"inconsistent movement at tick {i}")
        kinds = events(tick["events"])
        score += kinds.count("pickup")
        require(number(tick["score"]) == score <= LIGHTS, f"invalid score at tick {i}")
        status = "lost" if "loss" in kinds else "won" if i + 1 == FINISH else "playing"
        require(tick["status"] == status and ("win" in kinds) == (status == "won"),
                f"inconsistent outcome at tick {i}")
        if status != "playing":
            require(i + 1 == end, "ticks after terminal outcome")
    require(end == len(inputs) or status != "playing", "missing terminal outcome")
    if baseline is not None:
        require(ticks[0]["before"] == baseline[0]["before"] and ticks[:fork] == baseline[:fork],
                "changed initial firefly or pre-fork trace")
    return ticks


def first_field(left, right, path=""):
    if isinstance(left, dict) and isinstance(right, dict):
        for name in left:
            if left[name] != right[name]:
                return first_field(left[name], right[name], f"{path}.{name}".lstrip("."))
    if isinstance(left, list):
        for i, (a, b) in enumerate(zip(left, right)):
            if a != b:
                return first_field(a, b, f"{path}[{i}]")
        return f"{path}.length {len(left)} -> {len(right)}"
    return f"{path} {left} -> {right}"


def outcome(ticks):
    last = ticks[-1]
    return f"{last['status']} at boundary {len(ticks)}, score {last['score']}"


def compare(original, candidate):
    changed = [i for i, (a, b) in enumerate(zip(original, candidate), 1) if a != b]
    common = len(candidate)
    summary = (f"trace boundaries 1..{common}, {len(changed)} differing, "
               f"{len(original) - common} unmatched baseline")
    if changed:
        first = changed[0]
        field = first_field(original[first - 1], candidate[first - 1])
        summary += f"\n  first change at boundary {first} ({field}), last at {changed[-1]}"
    return summary


def replay(folder, recording, inputs, fork, baseline=None):
    (folder / "flight.json").write_bytes(recording)
    data = run(folder, "./retry", "--retry", "flight.json", str(fork))
    return validate(data, inputs, fork, baseline)


def retry(project, args):
    sources = snapshot(project)
    recording = read(args.flight) if args.flight else None
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        build(folder, sources)
        if recording is None:
            recording = run(folder, "./retry", "--straight", limit=FILE_LIMIT)
        inputs = flight(decode(recording))
        require(args.flight or inputs == "." * 144, "invalid straight flight")
        require(0 <= args.fork < len(inputs), "fork must name a recorded tick")
        original = replay(folder, recording, inputs, args.fork)
    print(f"Baseline (fork {args.fork}): {outcome(original)}", flush=True)
    failed = False
    for path in args.rules:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                build(folder, {**sources, RULE: read(path)})
                candidate = replay(folder, recording, inputs, args.fork, original)
            print(f"{path}: {outcome(candidate)}\n  {args.fork} pre-fork traces matched, "
                  f"{compare(original, candidate)}", flush=True)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            print(f"{path}: failed: {error}", file=sys.stderr)
            failed = True
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flight", type=Path, help="recorded JSON flight (default: fly straight)")
    parser.add_argument("--fork", type=int, default=137, help="first retry tick (default: 137)")
    parser.add_argument("rules", type=Path, nargs="+", help="trusted replacements for game/rule.blood")
    args = parser.parse_args()
    try:
        return retry(HERE, args)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"baseline failed: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
