"""Compare the Linux build with the page: every number, then pixels. Then use the page."""

import ctypes as c
import json
from pathlib import Path
import struct
import sys

HEAD, NUMBERS = 40, 40 + 4 * 20
NOTHING = (c.c_uint8 * 1)()


class Solver:
    """One world of solver.so, as solver.mjs has it for the page."""

    def __init__(self, path, workers):
        self.lib, self.workers, self.world = c.CDLL(str(path)), workers, None
        self.lib.sol_name.restype = c.c_char_p
        self.lib.sol_open.restype = c.c_void_p
        self.lib.sol_close.argtypes = [c.c_void_p]
        self.lib.sol_tick.argtypes = [c.c_void_p, c.c_void_p, c.c_int, c.c_int, c.c_void_p, c.c_int]
        self.lib.sol_save.argtypes = self.lib.sol_load.argtypes = [c.c_void_p, c.c_void_p, c.c_int]
        self.name = self.lib.sol_name()
        self.room = (c.c_uint32 * (1 << 17))()
        self.state = (c.c_uint8 * (1 << 20))()

    def close(self):
        if self.world:
            self.lib.sol_close(self.world)
        self.world = None

    def open(self):
        self.close()
        self.world = self.lib.sol_open(self.workers)

    def tick(self, words, build=False):
        n = self.lib.sol_tick(self.world, words, len(words) // 4, build, self.room, len(self.room))
        return None if n < 0 else c.string_at(self.room, 4 * n)

    def save(self):
        n = self.lib.sol_save(self.world, self.state, len(self.state))
        return None if not 0 <= n <= len(self.state) else c.string_at(self.state, n)

    def load(self, data):
        return self.lib.sol_load(self.world, data, len(data)) >= 0


class Yard:
    """A session of hst.so, and the jobs that it has for a solver."""

    def __init__(self, path, solver):
        self.lib, self.solver = c.CDLL(str(path)), solver
        name = solver.name if solver else b""
        pointer, size = c.c_void_p, c.c_size_t
        self.lib.hst_open.restype = c.c_uint64
        self.lib.hst_open.argtypes = [pointer, size]
        for call, args in {"drop": [], "job": [], "words": [pointer, size], "bytes": [pointer, size], "done": [c.c_uint32, c.c_bool, pointer, size, pointer, size],
                           "seek": [c.c_uint32, c.c_uint32], "again": [c.c_bool], "write": [pointer, size], "load": [pointer, size, pointer, size],
                           "read": [pointer, size], "result": [pointer, size]}.items():
            getattr(self.lib, "hst_" + call).argtypes = [c.c_uint64, *args]
        for call in ("seek", "again", "read"):
            getattr(self.lib, "hst_" + call).restype = c.c_bool
        self.id = self.lib.hst_open(name, len(name))
        self.states = {}

    def get(self, call, kind):
        n = getattr(self.lib, call)(self.id, NOTHING, 0)
        room = (kind * max(n, 1))()
        assert getattr(self.lib, call)(self.id, room, n) == n
        return c.string_at(room, n * c.sizeof(kind))

    def work(self):
        while job := self.lib.hst_job(self.id):
            words, data, well = b"", b"", True
            if job == 1:
                self.solver.open()
            elif job == 3:
                well = self.solver.load(self.get("hst_bytes", c.c_uint8))
            elif job == 5:
                data = self.solver.save()
            else:
                words = self.solver.tick(self.get("hst_words", c.c_uint32), job == 2)
                well, words = words is not None, words or b""
            self.lib.hst_done(self.id, job, well, words, len(words) // 4, data or b"", len(data or b""))

    def load(self, file):
        why = c.create_string_buffer(200)
        n = self.lib.hst_load(self.id, file, len(file), why, len(why))
        assert n == 0, why.raw[:n]

    def row(self, take, tick):
        out = (c.c_int32 * NUMBERS)()
        assert self.lib.hst_seek(self.id, take, tick) and self.lib.hst_read(self.id, out, NUMBERS)
        return out

    def look(self, take, tick):
        """What the game is at a boundary, without what is only about the session."""
        v = self.row(take, tick)
        for i in (0, 2, *range(18, 27)):
            v[i] = 0
        return bytes(v) + self.get("hst_result", c.c_uint32)


def runs(trace):
    """The runs and states that trace.mjs saved."""
    blob = trace.read_bytes()
    size = struct.unpack_from("<I", blob)[0]
    head, at = json.loads(blob[4:4 + size]), 4 + size

    def part(n):
        nonlocal at
        at += n
        return blob[at - n:at]
    takes = [(t["file"].encode(), [part(n) for n in t["rows"]]) for t in head["takes"]]
    states = [(s["take"], s["tick"], part(s["parts"]), part(s["bytes"]), [part(n) for n in s["jobs"]]) for s in head["states"]]
    assert at == len(blob) and len(takes) == 7 and len(states) == 3
    return head, takes, states


def numbers(root, trace):
    head, takes, states = runs(trace)
    # Every run on Linux, with each number of workers.
    for workers in (0, 1, 3, 8):
        solver = Solver(root / "solver.so", workers)
        y = Yard(root / "hst.so", solver)
        y.work()
        for file, rows in takes:
            y.load(file)
            y.work()
            for tick, row in enumerate(rows):
                assert y.look(1, tick) == row, (workers, tick)
            assert y.row(1, 0)[22] == -1
        # From a saved state of its own.
        for tick in (199, 700):
            assert y.lib.hst_seek(y.id, 0, tick) and y.lib.hst_again(y.id, False)
            y.work()
            assert y.row(0, tick)[21] == -1
        # And from a state of the other host.
        for take, tick, parts, state, jobs in states:
            solver.open()
            assert solver.tick(parts, True) == b"" and solver.load(state) and solver.save() == state
            for k, words in enumerate(jobs):
                assert solver.tick(words) == takes[take][1][tick + 1 + k][4 * NUMBERS:], (workers, take, tick + k)
            # A state that ends too early, or is of other bodies.
            solver.open()
            assert solver.tick(parts, True) == b"" and not solver.load(state[:-1])
        y.lib.hst_drop(y.id)
        solver.close()
    alone(root, head["game"], takes)
    ticks = sum(len(rows) - 1 for _, rows in takes)
    print(f"Linux and Wasm have the same {ticks} ticks of {len(takes)} runs: game, bodies, touches, sleep and hits, with 0, 1, 3 and 8 workers.")
    print(f"Linux goes on from {len(states)} states of the Wasm solver, and each tick is the same.")


def alone(root, game, takes):
    """Without any solver, the keys and the boxes give the same game."""
    y = Yard(root / "hst.so", None)
    for file, rows in takes:
        y.load(file)
        assert y.lib.hst_job(y.id) == 0
        for tick, row in enumerate(rows):
            want = struct.unpack_from(f"<{NUMBERS}i", row)
            v = y.row(1, tick)
            assert all(v[i] == want[i] for i in game), tick
    y.lib.hst_drop(y.id)


if __name__ == "__main__":
    numbers(Path(sys.argv[1]), Path(sys.argv[2]))
