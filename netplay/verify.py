#!/usr/bin/env python3
"""Run the orchard as real programs over UDP on this machine, and check their files.

python3 netplay/verify.py ORCHARD [REPORT.json]

The tests in Blood have the same cases on a line that is the same each time. Here the
clock, the sockets and the processes are real, so the numbers of packets differ from run
to run. What must hold does not.
"""
import json, os, pathlib, random, signal, socket, subprocess, sys, tempfile, time, zlib

ORCHARD = str(pathlib.Path(sys.argv[1]).resolve())
ENV = {"PATH": os.environ["PATH"]}


def run(*args, ok=0):
    done = subprocess.run([ORCHARD, *map(str, args)], capture_output=True, text=True, timeout=120, env=ENV)
    assert done.returncode == ok, (args, done.returncode, done.stdout, done.stderr)
    return json.loads(done.stdout) if ok == 0 and done.stdout.startswith("{") else done.stdout


def packed(body):
    """A file with a good sum."""
    return body + zlib.crc32(body).to_bytes(4, "little")


class Program:
    def __init__(self, *args):
        self.p = subprocess.Popen([ORCHARD, *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV)

    def end(self):
        out, err = self.p.communicate(timeout=120)
        assert self.p.returncode == 0, (self.p.returncode, out, err)
        return json.loads(out.splitlines()[-1])


def server(where, ticks, *more):
    s = Program("server", "--port", 0, "--ticks", ticks, "--seed", 7, "--journal", where / "journal", *more)
    s.port = json.loads(s.p.stderr.readline())["port"]
    return s


def client(s, where, token, ticks, *more):
    return Program("client", "--port", s.port, "--token", token, "--ticks", ticks, "--views", where / f"views{token}", *more)


def agree(where, least, *tokens):
    """The journal replays, and each client showed what the server had in every snapshot.

    Each client must have at least so many of them.
    """
    for t in tokens:
        got = run("replay", where / "journal", where / f"views{t}")
        assert got["replay"] == "the same" and got["client"].startswith(f"the same in all {got['views']} of"), got
        assert got["compared"] == got["views"] >= least, got
    return got["ticks"]


def main():
    report = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = pathlib.Path(scratch)

        def place(name):
            (root / name).mkdir()
            return root / name

        # A server and two clients at the speed of a game, and no other machine.
        w = place("two")
        s = server(w, 960)
        a, b = client(s, w, 11, 900), client(s, w, 12, 900)
        ends = [a.end(), b.end()]
        own = s.end()
        assert {e["seat"] for e in ends} == {0, 1} and all(e["line"] == "playing" and e["apart"] == 0 for e in ends), ends
        # What they guessed is nearly always what came. An uneven machine costs some of it.
        assert all(e["guessed"] > 250 and e["guessed right"] > 0.8 * e["guessed"] for e in ends), ends
        # 20 in each second. A busy machine can lose a few.
        assert agree(w, 280, 11, 12) == 960
        report["two clients"] = {"server": own, "clients": ends}
        # The same files without a network at all.
        if subprocess.run(["unshare", "-rn", "true"], capture_output=True, env=ENV).returncode == 0:
            alone = subprocess.run(["unshare", "-rn", ORCHARD, "replay", str(w / "journal"), str(w / "views11")], capture_output=True, text=True, env=ENV)
            assert alone.returncode == 0 and json.loads(alone.stdout)["client"].startswith("the same in all"), (alone.stdout, alone.stderr)
            report["without a network"] = True
        else:
            report["without a network"] = "not tried: this machine does not let a program give up its network"
        # A journal says nothing about what it does not have.
        (w / "nothing").write_bytes(packed(b"FNV1" + bytes(4)))
        assert run("replay", w / "journal", w / "nothing")["client"].startswith("unknown")
        whole = (w / "journal").read_bytes()
        (w / "short").write_bytes(packed(whole[:16] + (300).to_bytes(4, "little") + whole[20:20 + 300 * 14]))
        got = run("replay", w / "short", w / "views11")
        assert got["replay"] == "the same" and got["client"].startswith("unknown") and got["compared"] <= 100 < got["views"], got
        # A tick that comes out otherwise ends the comparison. No client is blamed for it.
        at = 20 + 400 * 14 + 6
        (w / "other").write_bytes(packed(whole[:at] + bytes([whole[at] ^ 1]) + whole[at + 1:-4]))
        got = run("replay", w / "other", w / "views11")
        assert got["replay"] == "differs at 401" and got["client"].startswith("unknown"), got
        run("show", w / "other", 401, ok=2), run("show", w / "other", 400), run("show", w / "journal", 961, ok=2)
        (w / "rules").write_bytes(packed(whole[:4] + b"\x09" + whole[5:-4]))
        run("replay", w / "rules", ok=2), run("show", w / "rules", 5, ok=2)

        # A bad line in both directions. One comes later and leaves before the end.
        w = place("bad")
        bad = ("--delay", 5, "--jitter", 6, "--loss", 100, "--twice", 50, "--old", 50)
        s = server(w, 1500, *bad)
        a = client(s, w, 11, 1400, *bad)
        time.sleep(6)
        b = client(s, w, 12, 600, "--leave", *bad)
        ends = [a.end(), b.end()]
        own = s.end()
        assert ends[1]["line"] == "left" and ends[0]["line"] == "playing" and all(e["apart"] == 0 for e in ends), ends
        agree(w, 300, 11), agree(w, 100, 12)
        assert "person 1" not in run("show", w / "journal", 1450)
        assert ends[0]["guessed"] > 200 and ends[0]["guessed right"] > 0.6 * ends[0]["guessed"], ends
        report["bad line"] = {"server": own, "clients": ends}

        # One is killed and starts again with its token. It has the same person. The
        # other one is killed for good, and the next client gets a new person there.
        w = place("killed")
        s = server(w, 1200, "--rate", 120)
        a, b = client(s, w, 11, 9000, "--rate", 120), client(s, w, 12, 1100, "--rate", 120)
        time.sleep(2)
        a.p.send_signal(signal.SIGKILL)
        a.p.communicate()
        time.sleep(1)
        again = client(s, w, 11, 600, "--rate", 120)
        ends = [again.end(), b.end()]
        s.end()
        agree(w, 150, 11, 12)
        people = [line.split(":")[0] for line in run("show", w / "journal", 1000).splitlines() if line.startswith("person")]
        assert people == ["person 0/1", "person 1/1"] and ends[0]["line"] == "playing", (people, ends)
        w = place("gone")
        s = server(w, 1500, "--rate", 120)
        a, b = client(s, w, 11, 1300, "--rate", 120), client(s, w, 12, 9000, "--rate", 120)
        time.sleep(1)
        b.p.send_signal(signal.SIGKILL)
        b.p.communicate()
        time.sleep(6.5)
        c = client(s, w, 13, 400, "--rate", 120)
        ends = [a.end(), c.end()]
        s.end()
        agree(w, 350, 11), agree(w, 100, 13)
        assert {ends[0]["seat"], ends[1]["seat"]} == {0, 1}
        names = [line.split(":")[0] for line in run("show", w / "journal", 1200).splitlines() if line.startswith("person")]
        assert sorted(names) == sorted([f"person {ends[0]['seat']}/1", f"person {ends[1]['seat']}/2"]), names
        report["killed and back, killed for good"] = names

        # Rubbish from another program, a lot of it. The game goes on for the others.
        w = place("rubbish")
        s = server(w, 600, "--rate", 120)
        a = client(s, w, 11, 560, "--rate", 120)
        noise, sent = random.Random(3), 0
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            until = time.monotonic() + 3
            while time.monotonic() < until:
                for _ in range(20):
                    body = noise.randbytes(noise.randrange(0, 1400))
                    line.sendto(b"FN\x02" + body if noise.random() < 0.5 else body, ("127.0.0.1", s.port))
                    sent += 1
                time.sleep(0.005)
        end, own = a.end(), s.end()
        agree(w, 150, 11)
        assert own["strays"] > 0.9 * sent and end["line"] == "playing" and end["apart"] == 0, (own, end)
        report["rubbish"] = {"sent": sent, "strays": own["strays"], "tick us": own["tick us"]}

        # Five at once. Four play, and the fifth hears that no seat is free.
        w = place("five")
        s = server(w, 240)
        ends = [c.end() for c in [client(s, w, 20 + k, 100) for k in range(5)]]
        s.end()
        assert sorted(e["line"] for e in ends) == ["playing"] * 4 + ["refused: no seat is free"], ends

        # A mistake in one client is found at its tick, and the server is right.
        w = place("mistake")
        s = server(w, 600, "--rate", 240)
        a, b = client(s, w, 11, 560, "--rate", 240), client(s, w, 12, 560, "--rate", 240, "--spoil", 300)
        a.end(), b.end(), s.end()
        agree(w, 150, 11)
        got = run("replay", w / "journal", w / "views12")
        assert got["replay"] == "the same" and 300 <= int(got["client"].split()[1].rstrip(":")) < 360 and "score of person" in got["client"], got
        report["mistake"] = got["client"]

        # No server, a port that is taken, damaged files and wrong words.
        end = Program("client", "--port", 9, "--token", 5, "--ticks", 60, "--rate", 240).end()
        assert end["line"] == "asking" and end["snapshots"] == 0
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            line.bind(("127.0.0.1", 0))
            run("server", "--port", line.getsockname()[1], "--ticks", 10, ok=2)
        whole = (root / "two" / "journal").read_bytes()
        for i, damaged in enumerate([b"", whole[:-1], whole[:900], whole + b"\0", whole[:200] + b"\xff" + whole[201:]]):
            (root / f"damaged{i}").write_bytes(damaged)
            run("replay", root / f"damaged{i}", ok=2)
        for wrong in [(), ("server",), ("server", "--ticks", "x"), ("lab", "--ticks", 10, "--clients", 5), ("client", "--port", 9, "--ticks", 5), ("replay", root / "none"), ("play",), ("server", "--ticks", 5, "--port", 70000)]:
            run(*wrong, ok=2)
        # Only this machine can reach the server.
        s = server(place("own"), 120)
        mine = [line.split() for line in pathlib.Path("/proc/net/udp").read_text().splitlines()[1:]]
        assert [m[1] for m in mine if m[1].endswith(f":{s.port:04X}")] == [f"0100007F:{s.port:04X}"]
        s.end()

        # Costs, and how much goes over the line.
        report["lab"] = {
            name: run("lab", "--ticks", 7200, "--seed", 7, "--clients", n, *line)
            for name, n, line in [("2 clients", 2, ()), ("4 clients", 4, ()), ("4 clients, bad line", 4, bad)]
        }
    text = json.dumps(report, indent=1)
    if len(sys.argv) > 2:
        pathlib.Path(sys.argv[2]).write_text(text + "\n")
    print(text)


main()
