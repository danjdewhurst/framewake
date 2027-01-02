"""Test Linux player loops with deterministic 512-frame audio pulls."""

import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import wave
import zlib


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ["engine", "sound", "desktop", "draw", "assets", "starter/game", "starter/scene",
            "starter/play", "starter/headless", "windpost/game", "windpost/scene",
            "windpost/player", "windpost/headless",
            "crossing", "player", "tools", "inspection", "recording", "studio/session",
            "studio/projects", "studio/levels", "births", "view2d", "view2d/fernway", "minimal/game", "minimal/scene", "minimal/recording"]
BLOCK = 3200


def build(folder):
    for package in PACKAGES:
        dest = folder / package
        dest.mkdir(parents=True)
        for path in (ROOT / package).glob("*.blood"):
            shutil.copyfile(path, dest / path.name)
    subprocess.run(["clang", "-std=c11", "-shared", "-fPIC", ROOT / "desktop/device.c",
                    "-o", folder / "libSDL2-2.0.so.0"], check=True, timeout=30)
    (folder / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(PACKAGES) + ' }\n')
    for game in ("play", "postplay", "player", "wake", "headless", "post"):
        subprocess.run(["blood", "build", game + ".main", "--release", "-o", game + ".bin"],
                       cwd=folder, check=True, timeout=120)


def check_startup(folder):
    # The library must load and expose the complete ABI before SDL_Init
    # creates device.pcm. A later failure must unwind partial video state.
    broken = folder / "broken"
    broken.mkdir()
    library = broken / "libSDL2-2.0.so.0"

    def refused(path, message, **flags):
        env = {"LD_LIBRARY_PATH": str(path), "HZ": "60", "PHASE": "0",
               "PULL": "0", "EVENTS": "", **flags}
        proc = subprocess.run(["./player.bin", "--demo"], cwd=folder, env=env,
                              capture_output=True, timeout=10)
        assert proc.returncode == 1 and message in proc.stderr, proc
        return proc.stderr

    library.touch()
    refused(broken, b"libSDL2-2.0.so.0")
    subprocess.run(["clang", "-std=c11", "-shared", "-fPIC", "-DSDL_GetTicks64=old_clock",
                    ROOT / "desktop/device.c", "-o", library], check=True, timeout=30)
    refused(broken, b"SDL_GetTicks64")
    assert not (folder / "device.pcm").exists()
    errors = refused(folder, b"SDL video: simulated failure", FAIL_TEXTURE="1")
    assert b"peak 0 gaps 0 remaining 0" in errors  # SDL_Quit ran after both destroys.


def samples(data):
    with wave.open(io.BytesIO(data)) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (48000, 2, 2)
        return wav.readframes(wav.getnframes())


def exported(folder, game):
    def command(*args):
        return subprocess.check_output(args, cwd=folder, timeout=10)

    if game == "play":
        (folder / "demo.json").write_bytes(command("./headless.bin", "--demo"))
        data = command("./headless.bin", "--audio", "demo.json")
    elif game == "postplay":
        # The delivery demo extends the ledge at tile (9, 10).
        (folder / "original").write_bytes(command("./post.bin", "generate", "42"))
        (folder / "edited").write_bytes(command("./post.bin", "paint", "original", "9", "10", "1"))
        data = command("./post.bin", "audio", "edited")
    else:
        data = command("./wake.bin", "audio", "route")
    return samples(data)


def check_packs(folder, run, summary):
    def post(*args):
        return subprocess.check_output(["./post.bin", *args], cwd=folder, timeout=10)

    (folder / "dusk.wpap").write_bytes(post("pack", "dusk"))
    frames, tracks = [], []
    capture = folder / "device.rgba"
    for flags in ((), ("--assets", "dusk.wpap")):
        capture.unlink(missing_ok=True)
        result, pcm, _ = run(60, "--demo", *flags, CAPTURE="1")
        assert result == summary
        expected = samples(post(*flags, "audio", "edited"))
        assert pcm == expected.ljust(len(pcm), b"\0")
        tracks.append(pcm)

        # draw.encode_png writes one IDAT chunk with filter zero on every row.
        rgba = capture.read_bytes()
        stride = 432 * 4
        assert len(rgba) == 240 * stride
        png = post(*flags, "frame", "edited", "0")
        assert png[37:41] == b"IDAT"
        rows = b"".join(b"\0" + rgba[i:i+stride] for i in range(0, len(rgba), stride))
        assert zlib.decompress(png[41:-16]) == rows
        frames.append(rgba)
    assert frames[0] != frames[1] and tracks[0] != tracks[1]


def busy_route(folder):
    def post(*args):
        return subprocess.check_output(["./post.bin", *args], cwd=folder, timeout=10)

    # Jump every other tick and collect a stamp every tick. At tick 6,
    # four jump effects and five stamp effects overlap.
    tiles = [str(n) for x in range(4, 14) for n in (x, 9, 5, x, 10, 1)]
    (folder / "flat").write_bytes(post("paint", "original", *tiles))
    (folder / "keys").write_bytes(b"62" * 5)
    (folder / "base").write_bytes(post("route", "flat", "keys"))
    (folder / "busy").write_bytes(post("tune", "base", "gravity", "16", "speed", "16", "jump_speed", "1"))
    return samples(post("audio", "busy"))


def breakpoints(folder, run):
    def explain(path, tick):
        return subprocess.check_output(["./headless.bin", "--explain", path, str(tick)],
                                       cwd=folder, timeout=10)

    straight = b'{"firefly":1,"inputs":"' + b"." * 144 + b'"}\n'
    (folder / "straight").write_bytes(straight)
    pickup = explain("straight", 54)
    loss = explain("straight", 143)
    win = explain("demo.json", 1199)
    assert [json.loads(line)["boundary"] for line in (pickup, loss, win)] == [55, 144, 1200]

    # Frame 14 owes four ticks. Stop after three, clear pending audio and
    # take just the remaining tick when P resumes without new elapsed time.
    for events, count in (("20:41,", 55), ("20:19,21:41,", 56),
                          ("19:79,20:19,21:41,", 56)):  # Right at the end changes nothing.
        result, pcm, clears = run(15, "--break", "pickup", "--record", phase=14,
                                  events=events, reports=pickup)
        assert json.loads(result) == {"firefly": 1, "inputs": "." * count}
        assert clears[1][0] == 14 and not any(pcm)

    result, _, _ = run(60, "--resume", "straight", "90", "--break", "loss", "--record",
                       events="1:19,100:41,", reports=loss)
    assert result == straight

    # A four-tick frame can leave zero through three ticks after the
    # pickup. The next 66 ms supply only three more. A device can pull
    # seven times before the next write. Check the full loss effect too.
    offline = samples(subprocess.check_output(
        ["./headless.bin", "--audio", "straight"], cwd=folder, timeout=10))
    for start, lead in ((51, 2), (52, 1), (53, 0), (54, 3)):
        for pull in (0, 127, 383, 511):
            result, pcm, clears = run(15, "--resume", "straight", str(start), "--break", "pickup",
                                      "--record", phase=14, pull=pull,
                                      events="0:19,2:19,40:41,", reports=pickup)
            assert result == straight and clears[-1] == (2, 0)
            # The earlier pickup tail was discarded, leaving only the loss.
            suffix = bytes((lead + 143 - 55) * BLOCK) + offline[143*BLOCK:]
            assert pcm == suffix.ljust(len(pcm), b"\0"), (start, pull)

    # At 16 Hz the resumption instead leaves 2,240 frames on the device
    # before four new blocks arrive. Keep the last block for the next
    # pump. Flushing would both cut sound and insert another lead.
    result, pcm, clears = run(16, "--resume", "straight", "51", "--break", "pickup",
                              "--record", pull=240, events="0:19,3:19,40:41,", reports=pickup)
    assert result == straight and clears == [(0, 0), (2, 5), (3, 5)]
    suffix = bytes((5 + 3 + 143 - 55) * BLOCK) + offline[143*BLOCK:]
    assert pcm == suffix.ljust(len(pcm), b"\0")

    # Fork on the second of the three owed ticks. Reproduce the original
    # lead after the fork without keeping the previous recording's voices.
    (folder / "fork").write_bytes(straight.replace(b"." * 57, b"." * 56 + b"U", 1))
    result, pcm, clears = run(15, "--resume", "fork", "54", "--break", "pickup", "--record",
                              phase=14, events="0:19,2:19,40:41,", reports=pickup)
    assert result == straight and clears == [(0, 0), (1, 0), (2, 0), (2, 0)]
    suffix = bytes((3 + 143 - 55) * BLOCK) + offline[143*BLOCK:]
    assert pcm == suffix.ljust(len(pcm), b"\0")

    # The replay must stay open on loss for longer than its normal timeout.
    # Navigate both ways, missing once at each end, then resume to auto-exit.
    result, _, clears = run(60, "--replay", "straight", "--break", "any", "--record",
                            events="70:19,400:48,401:47,402:47,403:48,404:19,",
                            reports=pickup + loss + pickup + loss)
    assert result == straight
    assert [at for at, _ in clears if at >= 400] == [401, 403, 404]

    result, _, clears = run(15, "--demo", "--break", "win", "--boxes", "--record",
                            events="400:19,", reports=win)
    assert result == (folder / "demo.json").read_bytes()
    assert clears[-1][0] == 400


def changing_rate(folder, run):
    # At 75 ms four ticks include the pickup. At 84 ms one more tick
    # is due but no device pull has occurred. It carries nonzero audio.
    def resume(events, **flags):
        return run(60, "--resume", "straight", "51", events=events, BURST="1", **flags)

    offline = samples(subprocess.check_output(
        ["./headless.bin", "--audio", "straight"], cwd=folder, timeout=10))
    expected = bytes(2*BLOCK) + offline[51*BLOCK:]
    assert any(expected[6*BLOCK:7*BLOCK])
    _, pcm, clears = resume("0:19,140:41,")
    assert clears == [(0, 0)] and pcm == expected.ljust(len(pcm), b"\0")

    # A pause discards the held block as well as the playing voice.
    _, pcm, clears = resume("0:19,3:19,4:19,12:41,")
    assert clears == [(0, 0), (3, 6), (4, 6)]
    assert pcm == expected[:6*BLOCK] + bytes(7*BLOCK)
    # A failed write of the held block disables sound without losing play.
    result, pcm, clears = resume("0:19,140:41,", FAIL_WRITE="7")
    assert b"tick 144" in result and clears == [(0, 0), (3, 6)]
    assert pcm == expected[:6*BLOCK]


def benchmarks(folder, offline, total):
    # At 25 Hz each five delays advance 2, 2, 3, 2, 3 ticks. Each flight
    # also presents the initial boundary before the first delay.
    def invoke(mode, *args, **flags):
        env = {"LD_LIBRARY_PATH": str(folder), "HZ": "25", "PHASE": "0",
               "PULL": "0", "EVENTS": "", **flags}
        return subprocess.run(["./play.bin", mode, "demo.json", *args], cwd=folder, env=env,
                              capture_output=True, timeout=10)

    normal = "--benchmark-normal"
    proc = invoke(normal, TRACE_FLIGHTS="1")
    assert proc.returncode == 0, proc
    digest = hashlib.sha256((folder / "demo.json").read_bytes()).hexdigest()
    header = f"mode=normal sha256={digest} warmup=1 flights=3"
    counts = ("ticks=1200 presentations=501 ticks_per_present=0:1,1:0,2:300,3:200,4:0 "
              "boundaries=1201 dropped_ticks=0 audio_overflows=0 heap_allocs=0 "
              "heap_bytes=0 buffer_copies=0 passed=true")
    assert proc.stdout.decode().splitlines() == [
        header, *(f"flight={i} {counts}" for i in range(1, 4))
    ], proc.stdout

    # Check SDL independently, including the unreported warmup and the
    # entire win sound. Only the last partial audio block gets padding.
    flights = re.findall(rb"presents (\d+) blocks (\d+) queued (\d+)", proc.stderr)
    assert [tuple(map(int, row)) for row in flights] == [
        (501, i * total, 0) for i in range(1, 5)
    ], proc.stderr
    assert b"gaps 0 remaining 0" in proc.stderr
    assert (folder / "device.pcm").read_bytes() == offline.ljust(total * BLOCK, b"\0") * 4

    # Skip 80 ms of reads, not simulation time. The second measured
    # flight discards queued audio on the batch ending at boundary 151.
    # The third starts clean, but cannot turn the whole run into a pass.
    interrupted = invoke(normal, HITCH="1")
    assert interrupted.returncode == 1, interrupted
    failed = counts.replace("audio_overflows=0", "audio_overflows=1").replace("passed=true", "passed=false")
    assert interrupted.stdout.decode().splitlines() == [
        header, f"flight=1 {counts}", f"flight=2 {failed}", f"flight=3 {counts}"
    ], interrupted.stdout
    assert re.findall(rb"^First audio overflow .+$", interrupted.stderr, re.M) == [
        b"First audio overflow flight=2 boundary=151 batch_ticks=3"
    ], interrupted.stderr
    assert (folder / "device.pcm").read_bytes()[-total * BLOCK:] == offline.ljust(total * BLOCK, b"\0")

    # Audio starts at frame 1040 and reads until 1099. Of 148 mixed
    # blocks, SDL has pulled 221 lots of 512 frames, leaving 20,992 bytes.
    assert re.findall(rb"^Audio backlog .+$", interrupted.stderr, re.M) == [
        b"Audio backlog queued_bytes=20992 buffered=false elapsed_ms=40 debt_before=0 debt_after=0"
    ], interrupted.stderr

    # The host stalls but SDL keeps reading. Two four-tick batches leave
    # three ticks due for a two-millisecond frame. Warm-up must still fail.
    catchup = invoke(normal, RECOVER="1", HZ="60", PHASE="59")
    assert catchup.returncode == 1, catchup
    assert re.findall(rb"^First audio overflow .+$", catchup.stderr, re.M) == [
        b"First audio overflow flight=0 boundary=116 batch_ticks=3"
    ], catchup.stderr
    assert re.findall(rb"^Audio backlog .+$", catchup.stderr, re.M) == [
        b"Audio backlog queued_bytes=20352 buffered=true elapsed_ms=2 debt_before=3 debt_after=0"
    ], catchup.stderr

    # The test device omits several optional queries. It reports an unknown
    # refresh and failed output-size lookup until the first resize.
    start = dict(sdl_version=None, video_driver=None, audio_driver=None, renderer=None,
                 window_width=768, window_height=432, output_width=None, output_height=None,
                 display_index=0, display_width=1920, display_height=1080, refresh_hz=None)
    focused = folder / "window-flags"
    focused.mkdir()
    subprocess.run(["clang", "-std=c11", "-shared", "-fPIC", ROOT / "desktop/smoke/window_flags.c",
                    "-o", focused / "libSDL2-2.0.so.0"], check=True, timeout=30)
    for driver, library, focus in (
        ("dummy", folder, [(None, None)] * 4),
        ('test "display"', focused, [(True, False), (False, True), (True, True), (False, False)]),
    ):
        kind = "dummy" if driver == "dummy" else "unverified"
        report = invoke(normal, "--device", LD_LIBRARY_PATH=str(library),
                        OBSERVE="1", VIDEO=driver, EVENTS="3:515,")
        assert report.returncode == 0 and report.stderr.count(b"device read") == 8, report
        lines = report.stdout.decode().splitlines()
        assert [line for line in lines if not line.startswith("device ")] == proc.stdout.decode().splitlines()
        before = dict(start, video_driver=driver)
        after = dict(before, window_width=1152, output_width=1500, output_height=820,
                     display_index=1, refresh_hz=144)
        records = [line for line in lines if line.startswith("device ")]
        assert len(records) == 4
        for i, line in enumerate(records):
            label, data = line.split(" data=", 1)
            assert label == f"device flight={i} driver={kind} redraw_requests={int(i == 0)}"
            record = json.loads(data)
            assert record["start"].pop("keyboard_focus") is focus[i][0]
            assert record["end"].pop("keyboard_focus") is focus[i][1]
            assert record == {"start": before if i == 0 else after, "end": after}
        assert (folder / "device.pcm").read_bytes() == offline.ljust(total * BLOCK, b"\0") * 4

    # Fail paced mode before the first real-time wait.
    for mode, flags, error in (
        ("--benchmark", {"SILENT": "1"}, b"Benchmark requires audio"),
        ("--benchmark", {"FAIL_WRITE": "1"}, b"Benchmark audio queue failed"),
        (normal, {"EVENTS": "3:513,"}, b"Benchmark interrupted flight=0 tick=4"),
        (normal, {"STALL": "1"}, b"Benchmark audio drain timed out"),
    ):
        proc = invoke(mode, **flags)
        assert proc.returncode == 1 and error in proc.stderr, proc
        assert b"flight=" not in proc.stdout, proc.stdout


def check(folder, game):
    def run(hz, *args, events="", phase=0, pull=0, reports=b"", **flags):
        env = {"LD_LIBRARY_PATH": str(folder), "HZ": str(hz), "EVENTS": events,
               "PHASE": str(phase), "PULL": str(pull), **flags}
        proc = subprocess.run(["./" + game + ".bin", *args], cwd=folder, env=env,
                              capture_output=True, timeout=10, check=True)
        if "--break" in args:
            traces = re.sub(rb"^(?:clear \d+ \d+|peak \d+ gaps \d+ remaining \d+)\n", b"",
                            proc.stderr, flags=re.MULTILINE)
            assert traces == reports, (args, events, traces, reports)
        pcm = (folder / "device.pcm").read_bytes()
        stats = re.search(rb"peak (\d+) gaps (\d+) remaining (\d+)", proc.stderr)
        peak, gaps, remaining = map(int, stats.groups())
        clears = [(int(at), int(blocks)) for at, blocks in
                  re.findall(rb"clear (\d+) (\d+)", proc.stderr)]
        assert peak <= 4800 + 512 and gaps == 0, (game, hz, phase, pull, stats.group())
        if not events and not flags:
            assert remaining == 0 and clears == [(0, 0)]
        if "FAIL_WRITE" in flags:
            assert proc.stderr.count(b"Audio queue failed") == 1
        return proc.stdout, pcm, clears

    args = ("--demo",)
    if game == "player":
        route = subprocess.check_output(["./wake.bin", "demo"], cwd=folder, timeout=10)
        (folder / "route").write_bytes(route)
        args = ("--replay", "route")
    summary, reference, _ = run(60, *args)
    ticks, first, total = {
        "play": (1200, 54, 1232), "postplay": (583, 51, 614), "player": (341, 29, 356)
    }[game]
    assert len(reference) == total * BLOCK
    # The device rounds up the final partial tick. Crossing's exporter
    # keeps a fixed half-second tail, including quiet time after the beacon.
    offline = exported(folder, game)
    size = max(len(offline), len(reference))
    assert offline.ljust(size, b"\0") == reference.ljust(size, b"\0")
    assert not any(reference[:first*BLOCK]) and any(reference[first*BLOCK:(first+1)*BLOCK])
    assert any(reference[(ticks-1)*BLOCK:ticks*BLOCK]) and any(reference[-2*BLOCK:])
    if game == "postplay":
        check_packs(folder, run, summary)
        busy = busy_route(folder)
        result, pcm, _ = run(60, "--route", "busy", events="60:41,")
        assert b"boundary 10, stamps 10/" in result, result
        assert pcm == busy.ljust(len(pcm), b"\0"), "overlapping jumps and stamps"
    # At 15 Hz the first batch can be three or four ticks. Change the
    # callback phase independently of the host's millisecond rounding.
    for hz, phase, pull in [(30, 0, 0), (144, 0, 0), (15, 0, 0), (15, 7, 0), (15, 14, 383)]:
        result, pcm, _ = run(hz, *args, phase=phase, pull=pull)
        lead = 2 * BLOCK if hz == 15 else 0
        assert result == summary and pcm == bytes(lead) + reference
    for flags in ({"SILENT": "1"}, {"FAIL_WRITE": "1"}):
        assert run(60, *args, **flags)[:2] == (summary, b"")
    result, stalled, clears = run(60, *args, STALL="1")
    # The seventh block fits in the mix buffer. A stalled device forces
    # a flush when the eighth arrives. Both new blocks are still in order.
    assert result == summary and clears[1] == (9, 6)

    if game == "player":
        assert summary == b"Boundary 341 | Outcome.Arrived\n"
        assert stalled == reference[:ticks*BLOCK]
        # Pause during a jump, then lose focus after resuming. Neither
        # transition may leak old voices into the following quiet ticks.
        _, pcm, clears = run(60, *args, events="32:19,36:19,39:513,45:512,49:41,")
        assert clears == [(0, 0), (32, 30), (36, 30), (39, 32), (45, 32)]
        assert pcm == reference[:30*BLOCK] + bytes(5*BLOCK)
        # Pause during the beacon for longer than the device timeout. A
        # restart after resume must still play the entire route again.
        result, pcm, clears = run(60, *args, events="343:19,540:19,541:21,")
        assert result == summary and clears == [(0, 0), (343, 345), (540, 345), (541, 345)]
        assert pcm == reference[:345*BLOCK] + reference
        return

    # Pause mid-effect, resume, lose and regain focus, step back, then
    # resume or take over. Check every flush and that no old tail returns.
    events = "57:19,60:19,66:513,71:512,"
    expected = [(0, 0), (57, 55), (60, 55), (66, 60), (71, 60), (76, 64), (80, 64)]
    if game == "play":
        _, pcm, clears = run(60, events=events + "76:80,80:19,85:21,95:41,")
        expected += [(85, 68)]
    else:
        _, pcm, clears = run(60, "--demo", events=events + "76:54,80:23,85:7,95:21,100:41,")
        expected += [(85, 64), (95, 73)]
    assert clears == expected and pcm == reference[:55*BLOCK] + bytes(22*BLOCK)

    if game == "play":
        benchmarks(folder, offline, total)
        breakpoints(folder, run)
        changing_rate(folder, run)
        # A pause or focus loss on the final frame must hold it until resume.
        for stop, resume in ((19, 19), (513, 512)):
            _, pcm, clears = run(60, "--demo", events=f"1202:{stop},1400:{resume},")
            assert [at for at, _ in clears] == [0, 1202, 1400]
            assert pcm == reference[:len(pcm)] and len(pcm) >= ticks * BLOCK

        # Follow the recording until steering changes during the first pickup.
        (folder / "flight").write_text(json.dumps({"firefly": 1, "inputs": "." * 65}))
        _, pcm, clears = run(60, "--resume", "flight", "0", events="1:19,60:26,61:-26,65:41,")
        assert clears == [(0, 0), (1, 0), (60, 58)]
        assert pcm == reference[:58*BLOCK] + bytes(5*BLOCK)

        # Fork on each tick of the first slow frame. Keep the pickup at
        # tick 54, after the two priming blocks and three quiet ticks.
        for fork in range(51, 55):
            flight = {"firefly": 1, "inputs": "." * fork + "U" + "." * 10}
            (folder / "flight").write_text(json.dumps(flight))
            _, pcm, clears = run(15, "--resume", "flight", "51", phase=7, pull=200, events="0:19,8:41,")
            assert clears == [(0, 0), (1, 0)]
            assert pcm == bytes(5 * BLOCK) + reference[54*BLOCK:78*BLOCK]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        build(folder)
        check_startup(folder)
        for game in ("play", "postplay", "player"):
            check(folder, game)
