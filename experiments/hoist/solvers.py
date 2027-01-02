"""Ask one solver behind solver.h what it can do, one operation at a time.

    python3 -IB solvers.py DIRECTORY

The directory has hst.so and solver.so. Each line comes from a run. Nothing here is from
the manual of a solver."""

import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import Solver, Yard, parted  # noqa: E402

ADD, REMOVE, JOIN, CUT, MOVE, PUSH, SPEED, RAY, SWEEP, OVERLAP, MEET, PUSH_AT, LIMB = range(1, 14)
BOX, BALL, CAN, PILL, WEDGE = range(1, 6)
STILL, LED, FREE = range(3)
ALL = 0xffffffff


def words(*values):
    return b"".join(struct.pack("<f" if isinstance(v, float) else "<I", v) for v in values)


def body(number, shape, motion, at, half, mask=ALL, fast=0, layer=1):
    return words(ADD, number, shape, motion, fast, layer, mask, .6, 500., *at, 0., 0., 0., 1., *half)


def parts(result):
    u, f = (struct.unpack(f"<{len(result) // 4}{k}", result) for k in "If")
    at, out = 4, []
    for count, size in zip(u, (15, 7, 6)):
        out.append([(u[i:i + size], f[i:i + size]) for i in range(at, at + count * size, size)])
        at += count * size
    return out


class World:
    def __init__(self, path, workers=0):
        self.solver = Solver(path, workers)
        self.solver.open()
        assert self.solver.tick(body(1, BOX, STILL, (0., -.5, 0.), (20., .5, 20.)), True) == b""

    def build(self, *commands):
        return self.solver.tick(b"".join(commands), True) is not None

    def run(self, ticks, *commands):
        """Some ticks. The commands come with the first one."""
        out = b""
        for k in range(ticks):
            out = self.solver.tick(b"".join(commands) if k == 0 else b"")
            if out is None:
                return None
        return parts(out)

    def place(self, out, number):
        return next(f[1:4] for u, f in out[0] if u[0] == number)


def shapes(path):
    for name, shape, half, rest in (("box", BOX, (.4, .4, .4), .4), ("ball", BALL, (.4, .4, .4), .4), ("can", CAN, (.5, .3, .3), .5),
                                    ("pill", PILL, (.3, .2, .2), None), ("wedge", WEDGE, (.5, .3, .4), .3)):
        w = World(path)
        ok = w.build(body(2, shape, FREE, (0., 1., 0.), half))
        out = ok and w.run(240)
        yield f"a {name}", bool(out) and (rest is None or abs(w.place(out, 2)[1] - rest) < .025)


def joints(path):
    def hang(kind, *numbers, other=2, size=.1):
        w = World(path)
        ok = w.build(body(2, BOX, STILL, (0., 5., 0.), (.1, .1, .1)), body(3, BALL, FREE, (1., 5., 0.), (size, size, size)), words(JOIN, 1, kind, 3 if not other else other, other and 3, *numbers))
        out = ok and w.run(900)
        return w.place(out, 3) if out else None
    at = hang(1, 0., 5., 0., 0., 0., 0., 0., 0.)
    yield "a joint at a point", at is not None and abs(math.dist(at, (0, 5, 0)) - 1) < .02
    at = hang(2, 0., 5., 0., 0., 0., 1., -.5, .5, size=.4)
    yield "a hinge with limits", at is not None and abs(math.atan2(5 - at[1], at[0]) - .5) < .03
    at = hang(3, 0., 5., 0., 1., 5., 0., 0., 2.)
    yield "a rope with a longest length", at is not None and 1.9 < math.dist(at, (0, 5, 0)) < 2.03
    # The ball starts above and to the side. Without a shortest length it falls past the box.
    def nearest(shortest):
        w = World(path)
        if not w.build(body(2, BOX, STILL, (0., 5., 0.), (.1, .1, .1)), body(3, BALL, FREE, (.3, 6., 0.), (.1, .1, .1)), words(JOIN, 1, 3, 2, 3, 0., 5., 0., .3, 6., 0., shortest, 2.)):
            return 0
        return min(math.dist(w.place(w.run(1), 3), (0, 5, 0)) for _ in range(300))
    yield "a rope with a shortest length too", nearest(0.) < .6 and nearest(.9) > .87
    at = hang(1, 0., 5., 0., 0., 0., 0., 0., 0., other=0)
    yield "a joint to the world without a body", at is not None and abs(math.dist(at, (0, 5, 0)) - 1) < .02


def motion(path):
    def shot(fast):
        w = World(path)
        assert w.build(body(2, BOX, STILL, (5., 1., 0.), (.02, 1., 1.)), body(3, BALL, FREE, (0., 1., 0.), (.06, .06, .06), fast=fast))
        out = w.run(5, words(SPEED, 3, 240., 0., 0.))
        return w.place(out, 3)[0]
    yield "a fast body stops at a thin wall", shot(1) < 5
    yield "and it goes through without that search", shot(0) > 5
    w = World(path)
    assert w.build(body(2, BOX, LED, (0., .5, 0.), (2., .5, 2.)), body(3, BOX, FREE, (0., 1.4, 0.), (.4, .4, .4)))
    for k in range(60):
        out = w.run(1, words(MOVE, 2, 0., .5 + .02 * (k + 1), 0., 0., 0., 0., 1.))
    yield "a led body lifts a free one", out is not None and abs(w.place(out, 3)[1] - 2.6) < .03
    w = World(path)
    assert w.build(body(2, BOX, FREE, (0., .4, 0.), (.4, .4, .4)))
    out = w.run(200)
    yield "what lies still falls asleep", out[0][1][0][14] == 1
    out = w.run(30, words(PUSH, 2, 600., 0., 0.))
    yield "a push wakes it", w.place(out, 2)[0] > .05
    w = World(path)
    assert w.build(body(2, BOX, FREE, (0., 3., 0.), (.4, .4, .4)), words(MEET, 2, 1, 2))
    yield "a body can meet others from now on", w.place(w.run(120), 2)[1] < -5
    # A load on a rope under a trolley that goes, stops and goes again.
    w = World(path)
    assert w.build(body(2, BOX, LED, (0., 5., 0.), (.3, .1, .3), mask=0), body(3, BOX, FREE, (0., 3., 0.), (.3, .3, .3)), words(JOIN, 1, 1, 2, 3, 0., 5., 0., 0., 0., 0., 0., 0.))
    x, good = 0., True
    for k in range(1200):
        x += .01 if k % 600 < 60 else 0
        good = good and w.run(1, words(MOVE, 2, x, 5., 0., 0., 0., 0., 1.)) is not None
    yield "a load hangs from a led body that goes and stops", good


def limbs(path):
    """What the cart and the falling person of the track need."""
    w = World(path)
    assert w.build(body(2, BOX, FREE, (0., 3., 0.), (.4, .4, .4)))
    out = w.run(1, words(PUSH_AT, 2, 0., 0., 100., .4, 3., 0.))
    # 256 kg, and 27.3 kg m² around each axis.
    yield "a push at a point also turns a body", bool(out) and abs(out[0][1][1][10] - 100 / 256) < .002 and abs(out[0][1][1][12] + 40 / 27.3) < .01

    def arm(kind, axis, side, lo, hi, cone, friction=0.):
        w = World(path)
        assert w.build(body(2, BOX, STILL, (0., 5., 0.), (.1, .1, .1)), body(3, BOX, FREE, (.5, 5., 0.), (.3, .05, .05)))
        if not w.build(words(LIMB, 1, kind, 2, 3, 0., 5., 0., *axis, *side, *axis, *side, lo, hi, cone, friction)):
            return None
        # It swings for a while. This is how far down it hangs then, in radians.
        x, y, _ = w.place(w.run(900), 3)
        return math.atan2(5 - y, x)
    angle = arm(1, (0., 0., 1.), (1., 0., 0.), -.5, 1., 0.)
    yield "an elbow stops at its limit", angle is not None and abs(angle - .5) < .03
    angle = arm(2, (1., 0., 0.), (0., 1., 0.), -.3, .3, .4)
    yield "a shoulder stops at its cone", angle is not None and abs(angle - .4) < .03
    yield "an axis that is not one metre long is refused", angle is not None and arm(2, (2., 0., 0.), (0., 1., 0.), -.3, .3, .4) is None


def questions(path):
    w = World(path)
    assert w.build(*(body(2 + k, BOX, STILL, (2. + 2 * k, 1., 0.), (.5, .5, .5), layer=1 << k) for k in range(3)))

    w.run(1)

    def ask(*command):
        out = w.run(1, words(*command))
        return out and [(u[1], round(f[2], 3), tuple(round(v) + 0. for v in f[3:])) for u, f in out[2]]
    yield "a ray gives all that it hits, in order", ask(RAY, 1, 1, ALL, 0, 0., 1., 0., 8., 0., 0.) == [(2, .188, (-1, 0, 0)), (3, .438, (-1, 0, 0)), (4, .688, (-1, 0, 0))]
    yield "a box on its way gives all that it hits, in order", ask(SWEEP, 1, 1, ALL, 0, 0., 1., 0., 8., 0., 0., .1, .1, .1) == [(2, .175, (-1, 0, 0)), (3, .425, (-1, 0, 0)), (4, .675, (-1, 0, 0))]
    yield "layers, masks and one exclusion count as in controller3d", ask(RAY, 1, 1, 6, 3, 0., 1., 0., 8., 0., 0.) == [(4, .688, (-1, 0, 0))]
    inside = ask(OVERLAP, 1, 1, ALL, 0, 1.45, 1., 0., .1, .1, .1)
    yield "a box that stands gives what it is in", inside is not None and [v[0] for v in inside] == [2]
    yield "and which way out is the shortest", bool(inside) and inside[0][2] == (-1, 0, 0)
    begun = ask(SWEEP, 1, 1, ALL, 0, 1.45, 1., 0., -2., 0., 0., .1, .1, .1)
    yield "a way that begins in something hits it at once", begun is not None and [v[:2] for v in begun] == [(2, 0)]
    w.solver.open()
    assert w.build(body(2, BOX, STILL, (2., 1., 0.), (.5, .5, .5)))
    yield "a question before the first tick of a world", [v[0] for v in ask(RAY, 1, 1, ALL, 0, 0., 1., 0., 8., 0., 0.)] == [2]


def states(path):
    def pile(workers):
        w = World(path, workers)
        assert w.build(*(body(2 + k, BOX, FREE, (.1 * (k % 3), .5 + .9 * k, 0.), (.4, .4, .4)) for k in range(12)))
        return w
    def play(w, n):
        return [w.solver.tick(b"") for _ in range(n)]
    w = pile(0)
    first = play(w, 90)
    saved, rest = w.solver.save(), play(w, 300)
    yield "the same commands give the same bits again", play(pile(0), 90) == first
    w = pile(0)
    yield "a world goes on from a saved state", w.solver.load(saved) and play(w, 300) == rest
    yield "a state that ends too early is refused", not pile(0).solver.load(saved[:len(saved) // 2])
    threads = lambda: len(list(Path("/proc/self/task").iterdir()))
    before, w = threads(), pile(3)
    many = threads() - before
    yield "workers share a tick", many == 3
    yield "the result is the same with them", play(w, 390) == first + rest if many == 3 else None
    w.solver.close()
    yield "it counts what memory it asks for", w.solver.lib.sol_asked() >= 0


def yard(root):
    solver = Solver(root / "solver.so", 0)
    y = Yard(root / "hst.so", solver)
    y.work()
    known = y.row(0, 960)[18]
    yield f"the recording of the yard ({known} of 960 ticks)", known == 960
    for tick in (30, 400, 800):
        assert y.lib.hst_seek(y.id, 0, tick) and y.lib.hst_again(y.id, False)
        y.work()
        yield f"the same again from its saved state before tick {tick}", list(y.row(0, tick)[i] for i in (4, 21)) == [1, -1]
    # The saved run of Jolt. Another solver cannot go its way, and the game still does.
    file = Path(__file__).with_name("recording.json").read_bytes()

    def played(solver):
        y = Yard(root / "hst.so", solver)
        y.work()
        y.load(file)
        y.work()
        return y
    y, alone = played(Solver(root / "solver.so", 0)), played(None)
    end = alone.row(1, 0)[2]
    same = all(parted(y.look(1, t))[1] == parted(alone.look(1, t))[1] for t in range(end + 1))
    yield f"the saved run of Jolt is the same game in all of its {end} ticks", same and end == 960
    agree, why = agreed(y, end)
    yield f"and the same bodies, touches and sleep{why}", agree
    # A solver that stops half way through the file compared nothing after that.
    weak = Solver(root / "solver.so", 0)
    real, left = weak.tick, [960 + end // 2]
    def tick(commands, build=False):
        left[0] -= not build
        return real(commands, build) if left[0] >= 0 else None
    weak.tick = tick
    half = played(weak).row(1, 0)
    # This says something only about a solver that comes as far as the failure.
    yield "a solver that fails on the way does not pass for the same", None if half[22] != -1 else half[18] == end // 2 and half[2] == end


def agreed(y, end):
    """Did the solver make every tick of the file, and each with the same bits?"""
    row = y.row(1, 0)
    made, first = row[18], row[22]
    if first != -1:
        return False, f" (until tick {first - 1})"
    return made == end, "" if made == end else f" (the solver made only {made} of {end} ticks)"


if __name__ == "__main__":
    root = Path(sys.argv[1])
    print(Solver(root / "solver.so", 0).name.decode())
    for group in (shapes, joints, motion, limbs, questions, states):
        for name, good in group(root / "solver.so"):
            print({True: "  yes ", False: "  no  ", None: "  -   "}[good] + name)
    for name, good in yard(root):
        print({True: "  yes ", False: "  no  ", None: "  -   "}[good] + name)
