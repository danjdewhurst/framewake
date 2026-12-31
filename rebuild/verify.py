"""Run real compiler edits in a private workspace, with no source changes in the checkout."""
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def exercise(binary, root):
    # Preserve the same package names and compiler pin as the actual game.
    members = ["engine", "draw", "sound", "crossing", "tools", "example", "ledges/model", "live",
               "inspection", "recording", "studio/session", "studio/projects",
               "minimal/game", "minimal/scene", "minimal/recording"]
    for folder in members:
        dest = root / folder
        dest.mkdir(parents=True)
        for file in Path(folder).glob("*.blood"):
            shutil.copyfile(file, dest / file.name)
    workspace = Path("workspace.blood").read_text().split("members:")[0]
    (root / "workspace.blood").write_text(workspace + "members: " + json.dumps(members) + "\n}\n")
    env = dict(os.environ, BLOOD_OFFLINE="1", TMPDIR=str(root))

    def build(entry, name):
        subprocess.run(["blood", "build", entry, "--release", "-o", str(root / name)],
                       cwd=root, env=env, timeout=120, check=True)

    build("wake.main", "wake")
    build("flight.terrain.main", "motion")
    demo = json.loads(subprocess.check_output([root / "wake", "demo"], timeout=10))
    scene = {"framewake_studio": 1, "name": "Rebuild", "original": demo,
             "trial": demo, "view": "original", "boundary": 29}
    project = root / "crossing.json"
    project.write_text(json.dumps(scene))
    motion = root / "motion.fwmr"
    subprocess.run([root / "motion", "--record", motion], check=True, timeout=10)
    source = root / "engine/controller.blood"
    old = source.read_text()
    new = old.replace("if jump { -rules.jump_speed }", "if jump { -rules.jump_speed + 1 }")
    assert new != old
    invalid = subprocess.run([binary, root / "missing.fwmr"], cwd=root, env=env,
                             stdin=subprocess.DEVNULL, timeout=140)
    assert invalid.returncode == 1
    for args, at in [(["--studio", project], 29), ([motion], 12)]:
        source.write_text(old)
        original_bytes = args[-1].read_bytes()
        with subprocess.Popen([binary, *args], cwd=root, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc, selectors.DefaultSelector() as ready:
            ready.register(proc.stdout, selectors.EVENT_READ)

            def ask(line, error=None):
                proc.stdin.write((line + "\n").encode())
                proc.stdin.flush()
                assert ready.select(140), f"timeout waiting for {line}"
                data = json.loads(proc.stdout.readline())
                assert data["ok"] == (error is None), (line, data)
                if error:
                    assert data["error"] == error, data
                return data

            try:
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
                assert proc.wait(timeout=10) == 0
            finally:
                if proc.poll() is None:
                    proc.kill()
        assert args[-1].read_bytes() == original_bytes
        assert not list(root.glob(".framewake-*.blood-tmp-*"))
        print(f"{args[-1].name} migrated at {at}, rejected changed prefix, rolled back and accepted")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="rebuild test ") as directory:
        exercise(Path(sys.argv[1]).resolve(), Path(directory))
