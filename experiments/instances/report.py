"""Check the paired samples and report median elapsed times in milliseconds."""
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from statistics import median

target = Path("target")
measurement = target / "measurement.json"
packages = ("instances", "tiles.so", "instances.html", "tiles.wasm")
sizes = (10, 1000, 10000)
counters = ("allocs", "bytes", "copies")


def timing(rows, key):
    values = [row[key] for row in rows]
    if None in values:
        return "n/a"
    mid = median(values)
    return f"{mid / 1e6:.6f}" if mid else "<clock"


def validate(host, samples):
    expected = [(n, t, 1 if (t + p) % 2 else n)
                for n in sizes for t in range(2, 7) for p in range(2)]
    if [(s["n"], s["tick"], s["draws"]) for s in samples] != expected:
        raise ValueError(f"{host}: missing or unpaired samples")
    for s in samples:
        if not (0 <= s["submit_ns"] <= s["through_read_ns"] and s["build_ns"] >= 0
                and (s["gpu_ns"] is None or s["gpu_ns"] >= 0)):
            raise ValueError(f"{host}: invalid timing")
        if any(s[key] != 0 for key in counters):
            raise ValueError(f"{host}: unexpected Blood allocation or copy")


def report(host, samples):
    print(host, "median ms")
    print("instances triangles draws stream_B constant_B build submit GPU through_read")
    for n in sizes:
        for draws in (n, 1):
            rows = [s for s in samples if s["n"] == n and s["draws"] == draws]
            stream = 16*n if draws == 1 else 0
            print(n, n*100, draws, stream, 16*n-stream,
                  *(timing(rows, key) for key in
                    ("build_ns", "submit_ns", "gpu_ns", "through_read_ns")))
    print("Warmed Blood totals", {k: sum(s[k] for s in samples) for k in counters})


def probe(limit, *command):
    output = subprocess.check_output(["timeout", "--kill-after=2s", limit, *command], text=True)
    lines = output.splitlines()
    return [json.loads(line) for line in lines[:-1]], json.loads(lines[-1])


def validate_evidence(host, evidence):
    version, memory = (("gl_version", "peak_rss_kib") if host == "native"
                       else ("chrome_version", "linear_bytes"))
    if (set(evidence) != {"renderer", "format", version, memory}
            or evidence["format"] != "RGB8, no MSAA"
            or type(evidence[memory]) is not int or evidence[memory] <= 0):
        raise ValueError(f"{host}: invalid drawable or memory evidence")
    for key in ("renderer", version):
        value = evidence[key]
        if (not isinstance(value, str) or not value.strip() or not value.isprintable()
                or re.search(r"(?:^|[\s=(])[/\\]|@", value)):
            raise ValueError(f"{host}: invalid {key}")


def measure(native_limit="60s", web_limit="90s"):
    # Run private copies so a later rebuild cannot change either probe or its sizes.
    with tempfile.TemporaryDirectory(dir=target) as directory:
        stage = Path(directory)
        for name in packages:
            shutil.copy(target / name, stage)
        result = {
            "bytes": {name: (stage / name).stat().st_size for name in packages},
            "evidence": {},
        }
        result["native"], result["evidence"]["native"] = probe(native_limit, stage / "instances")
        result["web"], result["evidence"]["web"] = probe(
            web_limit, "node", "web-test.cjs", stage / "instances.html")
        validate_run(result)
        pending = stage / measurement.name
        pending.write_text(json.dumps(result) + "\n")
        pending.replace(measurement)
        return result


def validate_run(result, *, legacy=False):
    for name in packages:
        if result["bytes"][name] <= 0:
            raise ValueError(f"empty package: {name}")
    for host in ("native", "web"):
        validate(host, result[host])
        if not legacy:
            validate_evidence(host, result["evidence"][host])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="measure both hosts before reporting")
    if parser.parse_args().run:
        result = measure()
    else:
        result = json.loads(measurement.read_text())
        validate_run(result, legacy="evidence" not in result)
    for host in ("native", "web"):
        print(host, result.get("evidence", {}).get(host, "evidence unavailable"))
        report(host, result[host])
    print("Package bytes")
    for name in packages:
        print(name, result["bytes"][name])
