"""Compare the release Linux and offline Wasm probes, then play the actual HTML."""

import base64
import hashlib
import json
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright
from browser import exercise, offline
from reference import FIELDS, MODES, NAMES, chart, check, compare, png, summary


def digest(data):
    return hashlib.sha256(data).hexdigest()


def compare_probes(work, evidence, web):
    linux = work / "linux"
    rows = [json.loads(line) for line in (linux/"rows.jsonl").read_text().splitlines()]
    frames, traces = web.pop("images"), web.pop("traces")
    native = {"device": (linux/"device.log").read_text().splitlines(), "rows": rows}
    report = {"fields": FIELDS, "native": native, "web": web, "frames": {}, "traces": {},
              "chart": {}, "size": [640, 360], "warmup_pairs": 6, "measured_pairs": 24}
    native["summary"] = summary(rows)
    web["summary"] = summary(web["rows"])
    check(all(a[:5] == b[:5] for a, b in zip(rows, web["rows"])), "device workload mismatch")

    for g, name in enumerate(NAMES):
        history = (linux/(name+".bin")).read_bytes()
        count = (1287, 352)[g]
        check(len(history) == count*280*4 and history == base64.b64decode(traces[name]),
              name+" native/web state mismatch")
        report["traces"][name] = {"boundaries": count, "sha256": digest(history)}
        for mode in MODES:
            key = name+"-"+mode
            a = (linux/(key+".rgba")).read_bytes()
            b = base64.b64decode(frames[key], validate=True)
            report["frames"][key] = compare(a, b)
            png(evidence/("native-"+key+".png"), a)
            png(evidence/("web-"+key+".png"), b)
        for width in (160, 256):
            for mode in range(3):
                key = f"chart-{g}-{width}-{mode}"
                a = (linux/(key+".rgba")).read_bytes()
                b = base64.b64decode(frames[key], validate=True)
                report["chart"][key] = {"native": chart(a, g, mode, width), "web": chart(b, g, mode, width)}
    # Prove the comparison catches a local error even if the devices agree.
    changed = bytearray(a)
    changed[4*(256*130+202)] ^= 128
    try:
        chart(changed, g, mode, width)
    except ValueError:
        return report
    raise ValueError("reference accepted a corrupted pixel")


def main(work):
    evidence = work/"bin/evidence"
    evidence.mkdir()
    issues = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", chromium_sandbox=True, headless=True,
                                    args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            page = offline(browser, work/"check/verify.html", issues)
            web = page.evaluate("window.results")
            page.close()
            web["chrome"] = browser.version
            check("SwiftShader" in web["renderer"], "Expected Chrome software renderer")
            report = compare_probes(work, evidence, web)
            exercise(browser, work/"bin/signal.html", evidence, issues)
            check(not issues, ("browser errors or unexpected requests", issues))
        finally:
            browser.close()
    report["release"] = {name: digest((work/"bin"/name).read_bytes())
                         for name in ("signal", "signal.html")}
    (evidence/"report.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    print("Checked 1,639 boundaries, both games and all twelve charts on Linux and Chrome", web["chrome"])
    print(web["renderer"])
    for device in ("native", "web"):
        for key, values in report[device]["summary"].items():
            print(device, key, "median through readback", values["frame_ns"]["median"]/1e6, "ms")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
