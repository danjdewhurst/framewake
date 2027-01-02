"""Run real compiler edits in a private workspace, with no source changes in the checkout."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import zlib
from tempfile import TemporaryDirectory


# Only the test workers have an exit callback. Queue a short job and
# publish its result after joining it. The supervisor must wait for both.
RETIRE = """
    defer {
        provide { std.tasks.PoolTasks } {
            scope {
                let job = fork {
                    std.tasks.sleep(std.time.millis(25)) ?? ()
                    "drained"
                }
                let message = std.tasks.Task.join_ok(move job)
                std.sys.write_text("MARKER", message) ?? ()
            }
        }
    }
"""


# Start work before the timeout. Waiting for EOF makes the reply late
# regardless of host load. The supervisor must discard several reads and
# still let the worker join its job before serving the original again.
LATE_REPLY = r"""
    if args[0] == "--resume-pair" {
        provide { std.tasks.PoolTasks } {
            let sent = std.sync.WaitFlag.new()
            defer std.sync.WaitFlag.close(move sent)
            scope {
                let job = fork {
                    let finished = sent.wait_timeout(15_000_000_000)
                    std.tasks.sleep(std.time.millis(25)) ?? ()
                    finished
                }
                let input = std.bytes.Bytes.with_capacity(1)
                let eof = (std.sys.Stdio.read_in_max(mut input, 1) ?? 1) == 0
                if eof {
                    let padding = std.text.repeat(" ", 32_768)
                    std.sys.Stdio.write_out("$padding{\"ok\":false}\n") ?? ()
                }
                sent.notify_all()
                if std.tasks.Task.join_ok(move job) && eof { std.sys.write_text("late-exit", "joined") ?? () }
            }
        }
        return 0
    }
"""


# A worker that ignores EOF must not renew the shutdown budget with each
# write. Limit the fixture itself to four seconds if a regression lets it run.
NOISY = r"""
    if args[0] == "--resume-pair" {
        std.sys.Stdio.write_out("hello\n") ?? ()
        let input = std.bytes.Bytes.with_capacity(1)
        for _ in 0u64..b"inspect\n".len() {
            input.clear()
            if (std.sys.Stdio.read_in_max(mut input, 1) ?? 0) != 1 { return 1 }
        }
        std.sys.Stdio.write_out("invalid inspection\n") ?? ()
        input.clear()
        if (std.sys.Stdio.read_in_max(mut input, 1) ?? 1) == 0 {
            std.sys.write_text("noisy-start", "eof") ?? ()
            provide { std.tasks.PoolTasks } {
                for _ in 0u64..200 {
                    std.sys.Stdio.write_out("late reply\n") ?? ()
                    std.tasks.sleep(std.time.millis(20)) ?? ()
                }
            }
            std.sys.write_text("noisy-end", "finished") ?? ()
        }
        return 0
    }
"""


@contextmanager
def session(binary, root, env, args):
    with subprocess.Popen([binary, *args], cwd=root, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc, selectors.DefaultSelector() as ready:
        ready.register(proc.stdout, selectors.EVENT_READ)

        def ask(line, error=None):
            proc.stdin.write((line + "\n").encode())
            proc.stdin.flush()
            assert ready.select(140), f"timeout waiting for {line}"
            raw = proc.stdout.readline()
            assert raw, f"worker exited waiting for {line}"
            data = json.loads(raw)
            assert data["ok"] == (error is None), (line, data)
            if error:
                assert data["error"] == error, data
            return data

        try:
            yield ask
            assert proc.wait(timeout=10) == 0
        finally:
            if proc.poll() is None:
                proc.kill()


def build(root, env, entry, name):
    subprocess.run(["blood", "build", entry, "--release", "-o", str(root / name)],
                   cwd=root, env=env, timeout=120, check=True)


def edited(text, start, change):
    assert text.count(start) == 1, start
    return text.replace(start, change)


def lower_jump(controller):
    return edited(controller, "if jump { -rules.jump_speed }", "if jump { -rules.jump_speed + 1 }")


def exercise(binary, root):
    # Preserve the same package names and compiler pin as the actual game.
    members = ["engine", "draw", "sound", "crossing", "tools", "example", "ledges/model", "live",
               "inspection", "recording", "studio/session", "studio/projects", "studio/levels",
               "minimal/game", "minimal/scene", "minimal/recording", "births", "view2d", "view2d/fernway"]
    for folder in members:
        dest = root / folder
        dest.mkdir(parents=True)
        for file in Path(folder).glob("*.blood"):
            shutil.copyfile(file, dest / file.name)
    workspace = Path("workspace.blood").read_text().split("members:")[0]
    (root / "workspace.blood").write_text(workspace + "members: " + json.dumps(members) + "\n}\n")
    env = dict(os.environ, BLOOD_OFFLINE="1", TMPDIR=str(root))

    build(root, env, "wake.main", "wake")
    build(root, env, "flight.terrain.main", "motion")
    demo = json.loads(subprocess.check_output([root / "wake", "demo"], timeout=10))
    scene = {"framewake_studio": 1, "name": "Rebuild", "original": demo,
             "trial": demo, "view": "original", "boundary": 29}
    project = root / "crossing.json"
    project.write_text(json.dumps(scene))
    motion = root / "motion.fwmr"
    subprocess.run([root / "motion", "--record", motion], check=True, timeout=10)
    source = root / "engine/controller.blood"
    old = source.read_text()
    new = lower_jump(old)
    invalid = subprocess.run([binary, root / "missing.fwmr"], cwd=root, env=env,
                             stdin=subprocess.DEVNULL, timeout=140)
    assert invalid.returncode == 1
    for args, at in [(["--studio", project], 29), ([motion], 12)]:
        source.write_text(old)
        original_bytes = args[-1].read_bytes()
        with session(binary, root, env, args) as ask:
            if at == 12:
                ask("step 12")
            ask("branch")
            if at == 12:
                ask("grace 1")
            before = ask("inspect")
            assert before["state"]["boundary"] == at
            if at == 29:
                source.write_text(old + "\ninvalid syntax here\n")
                ask("rebuild", "build_failed")
                assert ask("inspect") == before
                source.write_text(old)
                # A replacement can start but exit before the handshake.
                worker = root / "live/main.blood"
                normal = worker.read_text()
                worker.write_text(normal.replace('if args.len() == 2 && args[0] == "--resume" {',
                                                 'if args.len() == 2 && args[0] == "--resume" { return 1 }\n'
                                                 '    if args.len() == 2 && args[0] == "--resume" {'))
                ask("rebuild", "migration_failed")
                worker.write_text(normal)
                assert ask("inspect") == before
            source.write_text(new)
            migration = ask("rebuild")["migration"]
            assert migration["selected"] == at and migration["restore"] == at
            changed = migration["trial"] or migration["original"]
            assert changed["first_difference"] == at + 1, migration
            ask("rebuild", "preview_active")
            revised = ask("step 1")
            ask("rollback")
            assert ask("inspect") == before
            assert ask("step 1") != revised
            ask("rebuild", "migration_failed")
            assert ask("rewind 1") == before
            ask("rebuild")
            ask("accept")
            assert ask("step 1") == revised
            ask("rollback", "no_preview")
            assert ask("discard")["state"]["boundary"] == at
            assert not ask("inspect")["trial"]
            if at == 29:
                # The candidate exits before acknowledging quit. Keep stdin open
                # to prove the supervisor exits without waiting for another line.
                worker.write_text(normal.replace('let error = if bytes.len()',
                                                 'if command == "quit" { return true }\n    let error = if bytes.len()'))
                ask("rebuild")
                worker.write_text(normal)
                ask("quit", "candidate_lost")
            else:
                ask("quit")
        assert args[-1].read_bytes() == original_bytes
        assert not list(root.glob(".framewake-*.blood-tmp-*"))
        print(f"{args[-1].name} migrated at {at}, rejected changed prefix, rolled back and accepted")

    source.write_text(old)
    jump = root / "jump.fwmr"
    subprocess.run([root / "motion", "--retry", motion, "grace", "1", jump], check=True, timeout=10)
    for args, boundary, y in [([jump], 13, 8), (["--studio", project], 30, 177)]:
        paired(binary, root, env, args, boundary, y)


def paired(binary, root, env, args, at, y):
    """Use both production games. The follower still has the leader's jump in flight."""
    source = root / "engine/controller.blood"
    old = source.read_text()
    original = args[-1].read_bytes()
    archive = root / f"run-{at}.fwrn"
    restored = root / f"rollback-{at}.fwrn"
    accepted = root / f"accepted-{at}.fwrn"
    shortened = root / f"short-{at}.fwrn"
    worker = root / "live/main.blood"
    clean = worker.read_text()
    codec = root / "live/pair_archive.blood"
    schema = codec.read_text()

    def instrument(phase):
        # The callback lives in this executable alone. An immediate kill at
        # rollback or acceptance would skip it and leave no marker.
        name = f"retired-{at}-{phase}"
        entry = "let args = std.os.args()"
        worker.write_text(edited(clean, entry, entry + RETIRE.replace("MARKER", name)))
        return root / name

    def play(ask):
        start = ask("inspect")["state"]
        return [start] + [ask("step 1")["state"] for _ in range(start["end"] - start["boundary"])]

    first_exit = instrument("original")
    with session(binary, root, env, ["--paired", *args]) as ask:
        initial = ask("inspect")["state"]
        worker.write_text(clean)
        ask(f"step {at - initial['boundary']}")
        baseline = play(ask)
        before = ask(f"rewind {len(baseline) - 1}")
        assert before["state"] == baseline[0]
        assert baseline[0]["queue"] == [2, 2, 6] and baseline[0]["leader"]["jumped"]
        assert baseline[3]["follower"] == baseline[0]["leader"]
        checksum = ask(f"checkpoint {archive}")["archive_crc"]
        data = archive.read_bytes()
        assert data.startswith(b"FWRN") and zlib.crc32(data[:-4]) == checksum
        ask(f"save {archive}", "cannot_create")
        source.write_text(old + "\ninvalid syntax here\n")
        ask("rebuild", "build_failed")
        assert ask("inspect") == before
        source.write_text(old)
        codec.write_text(edited(schema, "PAIR_SCHEMA: u32 = 1", "PAIR_SCHEMA: u32 = 2"))
        ask("rebuild", "migration_failed")
        codec.write_text(schema)
        assert ask("inspect") == before
        # Refuse the queued jump after several successful candidate steps.
        source.write_text(edited(old, "let dy = if jump", "if jump { return .None }\n    let dy = if jump"))
        ask("rebuild", "migration_failed")
        assert ask("inspect") == before and not first_exit.exists()

        if at == 30:
            # A failed landing ends this trial early. Later observations are unknown.
            source.write_text(edited(old, "if jump { -rules.jump_speed }", "if jump { 0 }"))
            short = ask("rebuild")["migration"]
            assert short["checked_through"] == short["current_end"] < short["previous_end"]
            assert play(ask)[-1]["follower"]["outcome"] == 1
            ask(f"save {shortened}")
            ask("rollback")
            assert ask("inspect") == before
        else:
            # Lose the candidate on the final liveness check after a valid preview.
            commands = root / "live/pair_commands.blood"
            normal = commands.read_text()
            source.write_text(old)
            commands.write_text(edited(normal, "let archive_crc: Option<u32>",
                                       'if line == "inspect" && p.selected > p.start { return true }\n'
                                       '    let archive_crc: Option<u32>'))
            ask("rebuild")
            ask("step 1")
            ask("accept", "candidate_lost")
            commands.write_text(normal)
            assert ask("inspect") == before
            entry = "let args = std.os.args()"
            worker.write_text(edited(clean, entry, entry + LATE_REPLY))
            ask("rebuild", "migration_failed")
            assert ask("inspect") == before and (root / "late-exit").read_text() == "joined"
            worker.write_text(edited(clean, entry, entry + NOISY))
            ask("rebuild", "invalid_candidate")
            assert ask("inspect") == before and (root / "noisy-start").read_text() == "eof"
            assert not (root / "noisy-end").exists()
            worker.write_text(clean)

        # Any attempt to simulate tick zero in this build would also fail.
        guard = "if c.motion.grounded && c.motion.velocity.x == 0 && buttons.right { return .None }"
        source.write_text(edited(lower_jump(old), "let dx = if buttons.left", guard + "\n    let dx = if buttons.left"))
        discarded_exit = instrument("discarded")
        report = ask("rebuild")["migration"]
        assert report["selected"] == at and report["archive_crc"] == checksum
        assert report["previous_run"] == 1 and report["previous_end"] == baseline[-1]["boundary"]
        assert report["checked_through"] == min(report["previous_end"], report["current_end"])
        diff = dict(boundary=at + 3, actor="follower", field="y", before=y, after=y + 1)
        assert report["first_difference"] == diff, report
        ask("rebuild", "preview_active")
        ask("rewind 1", "cannot_rewind")
        preview = play(ask)
        for i, (a, b) in enumerate(zip(baseline, preview)):
            assert a["boundary"] == b["boundary"] and a["queue"] == b["queue"]
            if i < 3:
                assert a["leader"] == b["leader"] and a["follower"] == b["follower"]
        assert preview[3]["follower"]["jumped"] and preview[3]["follower"]["y"] == y + 1
        assert not discarded_exit.exists() and not first_exit.exists()
        ask("rollback")
        assert discarded_exit.read_text() == "drained" and not first_exit.exists()
        assert ask("inspect") == before and play(ask) == baseline
        ask(f"save {restored}")
        assert restored.read_bytes() == data
        assert ask(f"rewind {len(baseline) - 1}") == before
        last_exit = instrument("accepted")
        retry = ask("rebuild")["migration"]
        assert retry["current_run"] > report["current_run"] and retry["first_difference"] == diff
        ask("accept")
        assert first_exit.read_text() == "drained" and not last_exit.exists()
        ask("rollback", "no_preview")
        kept = play(ask)
        assert kept == [dict(row, run=retry["current_run"]) for row in preview]
        ask(f"save {accepted}")
        # A later preview must roll back to the accepted executable, with
        # the actors still carrying their original birth keys.
        worker.write_text(clean)
        assert ask(f"rewind {len(kept) - 2}")["state"] == kept[1]
        again = ask("rebuild")["migration"]
        assert again["previous_run"] == retry["current_run"] and again["first_difference"] is None
        ask("rollback")
        assert not last_exit.exists() and play(ask) == kept[1:]
        ask("quit")

    assert last_exit.read_text() == "drained"
    # The restart path must reproduce every state and the complete new file.
    build(root, env, "live.main", "standalone")
    source.write_text(old)
    repeated = root / f"repeated-{at}.fwrn"
    lines = "inspect\n" + "step 1\n" * (len(kept) - 1) + f"save {repeated}\nquit\n"
    def restart(path, boundary, fresh, commands):
        return subprocess.run([root / "standalone", "--resume-pair", path, str(boundary), str(fresh)],
                              cwd=root, env=env, text=True, input=commands, capture_output=True, timeout=10)

    # Check the guard really does refuse an attempted replay from spawn.
    refused = restart(archive, 0, retry["current_run"] + 2, "quit\n")
    assert refused.returncode == 1 and not refused.stdout
    replay = restart(archive, at, retry["current_run"], lines)
    assert replay.returncode == 0, replay.stderr
    records = [json.loads(line) for line in replay.stdout.splitlines()]
    assert records[0] == retry and [r["state"] for r in records[1:-2]] == kept
    assert repeated.read_bytes() == accepted.read_bytes() != data
    if at == 30:
        # Recover the unused controls after the old game ended early.
        longer = restart(shortened, at, retry["current_run"] + 3, f"step {len(kept)-1}\nquit\n")
        assert longer.returncode == 0, longer.stderr
        report2, last, _ = map(json.loads, longer.stdout.splitlines())
        assert report2["checked_through"] == report2["previous_end"] == short["current_end"]
        assert report2["current_end"] == kept[-1]["end"] and report2["first_difference"]["boundary"] == at + 3
        assert last["ok"] and last["state"] == dict(kept[-1], run=report2["current_run"])
    assert args[-1].read_bytes() == original and archive.read_bytes() == data
    assert not list(root.glob(".framewake-*.blood-tmp-*"))
    print(f"{args[-1].name} paired from {at}: {diff}, through {report['checked_through']}, "
          f"ends {report['previous_end']}/{report['current_end']}, rollback, acceptance, drain and restart passed")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    with TemporaryDirectory(prefix="rebuild test ") as directory:
        exercise(Path(sys.argv[1]).resolve(), Path(directory))
