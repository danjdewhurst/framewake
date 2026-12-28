"""Compare trusted Firefly movement rules offline. Native code is not sandboxed."""

import argparse
from contextlib import contextmanager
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
# The game package must type-check even when a local trial is unfinished.
# The baseline executable always runs ordinary movement via --baseline.
IDENTITY_RULE = (b"namespace game\n"
                 b"fn retry_motion(fly: Actor, input: Input, normal: i32) -> i32 { normal }\n")
FINISH = 1200
LIGHTS = 12
TARGETS = 3 * LIGHTS  # One light and at most two thorns per opening.
FILE_LIMIT = 65536
EVIDENCE_LIMIT = 8 * 1024 * 1024  # Two native reports, each capped at 4 MiB.
# Preserve Trace.report_json traversal even if a viewer reorders object keys.
FIELD_ORDER = ("result tick boundary input before after requested resolved score status events "
               "up down kind target index actor motion position size x y").split()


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
        try:
            resolved = folder.resolve()
        except RuntimeError as error:  # Python <3.13 reports a symlink loop here.
            raise ValueError(f"cannot resolve workspace member {folder}") from error
        require(resolved == folder and f'"{folder.relative_to(root)}"' in manifest,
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
    # Blood caches by workspace path and requires the cache outside the workspace.
    env = dict(os.environ, BLOOD_OFFLINE="1", TMPDIR=str(directory),
               XDG_CACHE_HOME=str(directory.parent / "cache"))
    env["PATH"] = os.pathsep.join(os.path.join(os.getcwd(), p) for p in os.get_exec_path())
    deadline = time.monotonic() + timeout
    with selectors.DefaultSelector() as pipes, subprocess.Popen(
            args, cwd=directory, env=env, start_new_session=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        out, err = bytearray(), bytearray()
        try:
            pipes.register(process.stdout, selectors.EVENT_READ, out)
            pipes.register(process.stderr, selectors.EVENT_READ, err)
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


@contextmanager
def workspace():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "workspace"
        folder.mkdir()
        yield folder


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
    require(all(n > 0 for n in obj["size"].values()), "invalid actor size")


def events(records, seen):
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
            # A pickup removes the light and a thorn ends the flight.
            # Neither can appear in a second contact in this recording.
            require(target["index"] not in seen, "repeated contact with a removed target")
            seen.add(target["index"])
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
    require(number(report["fork"]) == fork, "invalid fork")
    ticks, end = report["ticks"], number(report["end"])
    require(isinstance(ticks, list) and end == len(ticks), "invalid end")
    return validate_ticks(ticks, inputs, fork, baseline)


def validate_ticks(ticks, inputs, fork, baseline=None):
    require(0 <= fork < len(inputs), "invalid fork")
    require(isinstance(ticks, list) and fork < len(ticks) <= len(inputs), "invalid end")
    end = len(ticks)
    require(baseline is not None or end == len(inputs), "short baseline")
    score = 0
    seen = set()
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
        # Version 1 allows only vertical motion. The game clips the
        # request before reporting it, and a contact never blocks travel.
        move = tick["resolved"]
        require(tick["requested"] == move and move["x"] == 0 and move["y"] in (-2, 0, 2),
                f"invalid vertical motion at tick {i}")
        for pose in (before, after):
            require(0 <= pose["position"]["y"] <= 216 - pose["size"]["y"],
                    f"offscreen firefly at tick {i}")
        require(not i or before == ticks[i - 1]["after"], f"broken continuity at tick {i}")
        require(before["size"] == after["size"] and all(
            after["position"][k] - before["position"][k] == move[k] for k in "xy"),
            f"inconsistent movement at tick {i}")
        kinds = events(tick["events"], seen)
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
        for name in sorted(left, key=FIELD_ORDER.index):
            if left[name] != right[name]:
                return first_field(left[name], right[name], f"{path}.{name}".lstrip("."))
    if isinstance(left, list):
        for i, (a, b) in enumerate(zip(left, right)):
            if a != b:
                return first_field(a, b, f"{path}[{i}]")
        return f"{path}.length", len(left), len(right)
    return path, left, right


def outcome(ticks):
    last = ticks[-1]
    return f"{last['status']} at boundary {len(ticks)}, score {last['score']}"


def comparison(original, candidate):
    changed = [i for i, (a, b) in enumerate(zip(original, candidate), 1) if a != b]
    first = last = field = left = right = None
    if changed:
        first, last = changed[0], changed[-1]
        field, left, right = first_field(original[first - 1], candidate[first - 1])
    return dict(first=first, last=last, field=field, left=left, right=right,
                differing=len(changed), unmatched=len(original) - len(candidate))


def compare(original, candidate):
    facts = comparison(original, candidate)
    summary = (f"trace boundaries 1..{len(candidate)}, {facts['differing']} differing, "
               f"{facts['unmatched']} unmatched baseline")
    if facts["first"] is not None:
        summary += (f"\n  first change at boundary {facts['first']} "
                    f"({facts['field']} {facts['left']} -> {facts['right']}), last at {facts['last']}")
    return summary


def save(path, inputs, fork, original, candidate):
    evidence = dict(evidence=1, course=1, flight=dict(firefly=1, inputs=inputs), fork=fork,
                    baseline=original, candidate=candidate, comparison=comparison(original, candidate))
    data = json.dumps(evidence, separators=(",", ":")).encode() + b"\n"
    require(len(data) <= EVIDENCE_LIMIT, "evidence exceeds size limit")
    # A same-directory hard link publishes a complete file only if the name
    # is still free. A preflight existence check followed by rename could clobber it.
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(stream.name, path)
    finally:
        # Cleanup must not turn a published result into an apparent failure
        # or hide an earlier write error.
        try:
            os.unlink(stream.name)
        except FileNotFoundError:
            pass
        except OSError as error:
            print(f"Warning: could not remove temporary file {stream.name}: {error}", file=sys.stderr)


def show(path):
    obj = decode(read(path, EVIDENCE_LIMIT))
    fields(obj, "evidence course flight fork baseline candidate comparison")
    require(number(obj["evidence"]) == number(obj["course"]) == 1, "wrong evidence version or course")
    inputs = flight(obj["flight"])
    fork = number(obj["fork"])
    original = validate_ticks(obj["baseline"], inputs, fork)
    candidate = validate_ticks(obj["candidate"], inputs, fork, original)
    facts = comparison(original, candidate)
    saved = obj["comparison"]
    fields(saved, " ".join(facts))
    # Python compares True and 1 (and 1.0) as equal. Require exact JSON types.
    require(all(type(saved[k]) is type(v) and saved[k] == v for k, v in facts.items()),
            "inconsistent comparison")
    print(f"Baseline (fork {fork}): {outcome(original)}")
    print_trial("Candidate", fork, original, candidate)


def print_trial(label, fork, original, candidate):
    print(f"{label}: {outcome(candidate)}\n  {fork} pre-fork traces matched, "
          f"{compare(original, candidate)}", flush=True)


def replay(folder, recording, inputs, fork, baseline=None):
    (folder / "flight.json").write_bytes(recording)
    mode = "--baseline" if baseline is None else "--retry"
    data = run(folder, "./retry", mode, "flight.json", str(fork))
    return validate(data, inputs, fork, baseline)


def retry(project, args):
    sources = snapshot(project)
    recording = read(args.flight) if args.flight else None
    with workspace() as folder:
        build(folder, {**sources, RULE: IDENTITY_RULE})
        if recording is None:
            recording = run(folder, "./retry", "--straight", limit=FILE_LIMIT)
        inputs = flight(decode(recording))
        require(args.flight or inputs == "." * 144, "invalid straight flight")
        require(0 <= args.fork < len(inputs), "fork must name a recorded tick")
        original = replay(folder, recording, inputs, args.fork)
    print(f"Baseline (fork {args.fork}): {outcome(original)}", flush=True)
    failed = False
    for path in args.rules:
        published = False
        try:
            with workspace() as folder:
                build(folder, {**sources, RULE: read(path)})
                candidate = replay(folder, recording, inputs, args.fork, original)
            if args.save is not None:
                save(args.save, inputs, args.fork, original, candidate)
                published = True
            print_trial(path, args.fork, original, candidate)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            if published:
                print(f"Saved {args.save}. Could not print the summary: {error}", file=sys.stderr)
            else:
                print(f"{path}: failed: {error}", file=sys.stderr)
            failed = True
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flight", type=Path, help="recorded JSON flight (default: fly straight)")
    parser.add_argument("--fork", type=int, help="first retry tick (default: 137)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--save", type=Path, help="save one validated comparison to a new file")
    mode.add_argument("--show", type=Path, help="validate and print saved evidence without Blood")
    parser.add_argument("rules", type=Path, nargs="*", help="trusted replacements for game/rule.blood")
    args = parser.parse_args()
    if args.show is not None:
        if args.rules or args.flight is not None or args.fork is not None:
            parser.error("--show takes no rules, --flight or --fork")
        try:
            show(args.show)
            return 0
        except (OSError, ValueError) as error:
            parser.exit(1, f"invalid evidence: {error}\n")
    if not args.rules or (args.save is not None and len(args.rules) != 1):
        parser.error("provide at least one rule, exactly one with --save")
    if args.fork is None:
        args.fork = 137
    try:
        return retry(HERE, args)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"baseline failed: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
