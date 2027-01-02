"""Two designers, two branches and git. Runs offline in a temporary folder.

python3 -IB tools/merge_verify.py WAKE ASSETTOOL [--studio] [KEEP_DIR]

--studio also opens the merged level in target/framewake.html, and needs Node.js.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
words = [w for w in sys.argv[1:] if w != "--studio"]
wake, assets = (str(Path(p).resolve()) for p in words[:2])
keep = Path(words[2]).resolve() if len(words) > 2 else None
ENV = {"PATH": os.environ["PATH"], "HOME": "/nonexistent", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "WAKE": wake,
       "GIT_AUTHOR_NAME": "Designer", "GIT_AUTHOR_EMAIL": "designer@example.invalid", "GIT_COMMITTER_NAME": "Designer", "GIT_COMMITTER_EMAIL": "designer@example.invalid"}


def run(*words, cwd, status=0, errors=False):
    got = subprocess.run([str(w) for w in words], cwd=cwd, env=dict(os.environ) if words[0] == "node" else ENV, capture_output=True, text=True, timeout=120)
    assert status in (None, got.returncode), (words, got.returncode, got.stdout[-2000:], got.stderr[-2000:])
    return got.stderr if errors else got.stdout


def edit(path, change):
    p = json.loads(path.read_text())
    change(p, {e["id"]: e for s in p["scenes"] for e in s["entities"]})
    path.write_text(json.dumps(p, indent=4) + "\n")


def ours(p, e):
    e[36]["rect"].update(x=40, width=96)  # The low shelf gets longer to the left.
    e[3]["name"] = "Old willow"


def theirs(p, e):
    e[47]["rect"]["x"] = 32  # The scout starts further to the right.
    p["scenes"][0]["entities"].append({"id": p["next_id"], "parent": 0, "name": "Lantern stone", "kind": "Wall", "rect": {"x": 96, "y": 32, "width": 32, "height": 16}})
    p["next_id"] += 1


def rival(p, e):
    e[36]["rect"].update(x=56, width=80)
    e[3]["name"] = "Young willow"


def carry(p, e):
    """The group with the old willow goes to the other scene. In the folder its file changes places."""
    group = [x for x in p["scenes"][0]["entities"] if 2 in (x["id"], x["parent"])]
    p["scenes"][0]["entities"] = [x for x in p["scenes"][0]["entities"] if x not in group]
    p["scenes"][1]["entities"] += group


def plant(p, e):
    things = p["scenes"][0]["entities"]
    things.insert(things.index(e[16]) + 1, {"id": p["next_id"], "parent": 2, "name": "Young willow", "kind": "Tree", "rect": dict(e[3]["rect"], x=e[3]["rect"]["x"] + 8)})
    p["next_id"] += 1


def start(where, folder, changes=(ours, theirs, rival)):
    """A repository with a level, and a branch for each designer."""
    where.mkdir()
    git = lambda *w, status=0: run("git", *w, cwd=where, status=status)
    git("init", "-q", "-b", "main")
    level = where / "yard.fwproject.json"
    run(wake, "level", "example", level, cwd=where)
    saved = level.read_text()
    if folder:
        level.unlink()
    else:
        (where / ".gitattributes").write_text("*.fwproject.json merge=fwlevel\n")
        git("config", "merge.fwlevel.name", "Framewake level")
        git("config", "merge.fwlevel.driver", f"'{wake}' level merge %O %A %B %A --replace")

    def put(change):
        level.write_text(saved)
        if change:
            edit(level, change)
        if folder:
            if (where / "yard").exists():
                git("rm", "-rq", "yard")
            run(wake, "level", "split", level, "yard", cwd=where)
            level.unlink()
        git("add", "-A")
        git("commit", "-qm", change.__name__ if change else "base")

    put(None)
    for change in changes:
        git("checkout", "-qb", change.__name__, "main")
        put(change)
    return git, level


def one_file(tmp):
    git, level = start(tmp / "file", False)
    done = {}
    for a, b in (("ours", "theirs"), ("theirs", "ours")):
        git("checkout", "-q", "-B", "try", a)
        git("merge", "-q", "--no-edit", b)
        done[a] = level.read_bytes()
    assert done["ours"] == done["theirs"], "the two orders differ"
    if keep:
        keep.mkdir(exist_ok=True)
        (keep / "merged.fwproject.json").write_bytes(done["ours"])
    p = json.loads(done["ours"])
    things = {e["id"]: e for s in p["scenes"] for e in s["entities"]}
    assert things[36]["rect"]["x"] == 40 and things[3]["name"] == "Old willow" and things[47]["rect"]["x"] == 32 and things[48]["name"] == "Lantern stone"
    before = {e["id"]: e for s in json.loads(git("show", "main:yard.fwproject.json"))["scenes"] for e in s["entities"]}
    changed = {i for i in things if things[i] != before.get(i)}
    assert changed == {3, 36, 47, 48}, changed

    # Both designers checked their own version. Only the merge has the shelf over the scout.
    (tmp / "walk.json").write_text(json.dumps({"version": 1, "scene": 34, "inputs": [4] * 12}))
    (tmp / "plays").mkdir()
    for name in ("main", "ours", "theirs"):
        (tmp / f"{name}.json").write_text(git("show", f"{name}:yard.fwproject.json"))
    (tmp / "merged.json").write_bytes(done["ours"])
    run(wake, "level", "record", tmp / "theirs.json", tmp / "walk.json", tmp / "plays/up.fwrn", cwd=tmp)
    check = lambda a, b, status: json.loads(run(wake, "level", "check", tmp / a, tmp / b, tmp / "plays", cwd=tmp, status=status))
    alone = check("theirs.json", "theirs.json", 0)
    both = check("theirs.json", "merged.json", 1)
    assert alone["totals"]["failed"] == 0 and both["totals"]["failed"] == 1 and "36" in json.dumps(both), both

    # A conflict stops git. The file is still the whole project of ours, and git has all three.
    git("checkout", "-q", "-B", "try", "ours")
    git("merge", "-q", "--no-edit", "rival", status=1)
    assert level.read_text() == git("show", "ours:yard.fwproject.json")
    for stage, name in (("1", "main"), ("2", "ours"), ("3", "rival")):
        text = git("show", f":{stage}:yard.fwproject.json")
        assert text == git("show", f"{name}:yard.fwproject.json")
        (tmp / f"stage{stage}.json").write_text(text)
    words = [wake, "level", "merge", tmp / "stage1.json", tmp / "stage2.json", tmp / "stage3.json"]
    look = (keep or tmp) / "look"
    report = json.loads(run(*words, tmp / "solved.json", "--preview", look, cwd=tmp, status=1))
    assert [c["at"] for c in report["conflicts"]] == ["object/3/name", "object/36/width", "object/36/x"] or sorted(c["at"] for c in report["conflicts"]) == ["object/3/name", "object/36/width", "object/36/x"], report
    assert report["scenes"] == [1, 34] and not (tmp / "solved.json").exists()
    assert sorted(f.name for f in look.iterdir()) == sorted(["report.json"] + [f"{s}.fwproject.json" for s in ("base", "ours", "theirs")] + [f"scene-{n}-{s}.png" for n in (1, 34) for s in ("base", "ours", "theirs")])
    takes = ["--take", "object/3/name=ours", "--take", "object/36/x=theirs", "--take", "object/36/width=theirs"]
    run(*words, level, "--replace", *takes, cwd=tmp)
    git("add", "-A")
    git("commit", "-qm", "both")
    e = {e["id"]: e for s in json.loads(level.read_text())["scenes"] for e in s["entities"]}
    assert e[3]["name"] == "Old willow" and e[36]["rect"]["x"] == 56 and e[36]["rect"]["width"] == 80
    return done["ours"]


def a_folder(tmp, want):
    git, level = start(tmp / "folder", True)
    where = tmp / "folder"
    script = root / "tools/merge_folder.sh"
    names = git("diff", "--name-only", "main", "ours").split()
    assert names == ["yard/scenes/1/2.json", "yard/scenes/34/35.json"], names
    lines = [l for l in git("diff", "-U0", "main", "ours").splitlines() if l[0] in "+-" and l[:3] not in ("+++", "---")]
    assert len(lines) == 4, lines
    for a, b in (("ours", "theirs"), ("theirs", "ours")):
        git("checkout", "-q", "-B", "try", a)
        git("merge", "-q", "--no-commit", "--no-ff", b)
        run("sh", script, "yard", cwd=where)
        git("commit", "-qm", "both")
        run(wake, "level", "join", "yard", tmp / f"{a}.joined", cwd=where)
        assert (tmp / f"{a}.joined").read_bytes() == want
    # Work that is in no commit stops it, and nothing changes. A name with a star is only a name.
    git("checkout", "-q", "-B", "try", "ours")
    git("merge", "-q", "--no-commit", "--no-ff", "theirs")
    tree = lambda: {str(f.relative_to(where)): f.read_bytes() for f in (where / "yard").rglob("*") if f.is_file()}
    for name in ("yard/level.json", "yard/notes.txt"):
        before = tree()
        (where / name).write_bytes(before.get(name, b"") + b" ")
        mine = tree()
        assert name in run("sh", script, "yard", cwd=where, status=2, errors=True) and tree() == mine
        (where / name).write_bytes(before[name]) if name in before else (where / name).unlink()
    # The same if the change is in the index.
    (where / "yard/level.json").write_bytes(before["yard/level.json"] + b" ")
    git("add", "yard/level.json")
    mine, index = tree(), git("ls-files", "-s")
    assert "yard/level.json" in run("sh", script, "yard", cwd=where, status=2, errors=True) and (tree(), git("ls-files", "-s")) == (mine, index)
    (where / "yard/level.json").write_bytes(before["yard/level.json"])
    git("add", "yard/level.json")
    # Git cannot take the result. Then the old folder comes back, whole.
    mine, lock = tree(), where / ".git/index.lock"
    lock.touch()
    assert "as it was" in run("sh", script, "yard", cwd=where, status=128, errors=True) and tree() == mine
    lock.unlink()
    run("sh", script, "yard", cwd=where)
    git("commit", "-qm", "both")
    run(wake, "level", "join", "yard", tmp / "again.joined", cwd=where)
    assert (tmp / "again.joined").read_bytes() == want
    # Text marks are no project. Nothing changes until somebody chooses.
    git("checkout", "-q", "-B", "try", "ours")
    git("merge", "-q", "--no-commit", "--no-ff", "rival", status=1)
    assert "<<<<<<<" in (where / "yard/scenes/34/35.json").read_text()
    run(wake, "level", "join", "yard", tmp / "no", cwd=where, status=2)
    # Somebody starts to solve a file by hand. That is work too, in the folder and in the index.
    hand = where / "yard/scenes/34/35.json"
    marks, index = hand.read_bytes(), git("ls-files", "-s")
    for change in (marks + b"\n", marks.replace(b"=======\n", b"")):
        hand.write_bytes(change)
        assert "scenes/34/35.json" in run("sh", script, "yard", cwd=where, status=2, errors=True) and hand.read_bytes() == change and git("ls-files", "-s") == index
    git("add", "yard/scenes/34/35.json")
    solved = git("ls-files", "-s")
    assert "scenes/34/35.json" in run("sh", script, "yard", cwd=where, status=2, errors=True) and hand.read_bytes() == change and git("ls-files", "-s") == solved
    git("merge", "--abort")
    git("merge", "-q", "--no-commit", "--no-ff", "rival", status=1)
    assert hand.read_bytes() == marks
    run("sh", script, "yard", cwd=where, status=1)
    assert "<<<<<<<" in (where / "yard/scenes/34/35.json").read_text() and not (tmp / "no").exists()
    run("sh", script, "yard", *[w for at in ("object/3/name", "object/36/x", "object/36/width") for w in ("--take", f"{at}=theirs")], cwd=where)
    git("commit", "-qm", "both")
    assert git("diff", "--stat", "rival", "--", "yard") == ""


def a_region_moves(tmp):
    where = tmp / "regions"
    git, level = start(where, True, (carry, plant))
    done = []
    for a, b in (("carry", "plant"), ("plant", "carry")):
        git("checkout", "-q", "-B", "try", a)
        run("git", "merge", "-q", "--no-commit", "--no-ff", b, cwd=where, status=None)
        run("sh", root / "tools/merge_folder.sh", "yard", cwd=where)
        git("commit", "-qm", "both")
        run(wake, "level", "join", "yard", tmp / f"{a}.joined", cwd=where)
        done.append((tmp / f"{a}.joined").read_text())
    assert done[0] == done[1]
    scenes = json.loads(done[0])["scenes"]
    assert [e["name"] for e in scenes[1]["entities"] if e["parent"] == 2][-1] == "Young willow" and not [e for e in scenes[0]["entities"] if 2 in (e["id"], e["parent"])]


def sounds(tmp):
    make = lambda *w, status=0: run(assets, *w, cwd=root, status=status)
    for game, effect in (("windpost", 2), ("tidewatch", 2)):
        home = tmp / game
        home.mkdir()
        for name in ("base", "ours", "theirs"):
            make("init", game, 903, home / name)
        made = json.loads((home / "base/project.json").read_text())["files"]
        make("set", home / "ours", effect, 40)
        other = home / "theirs/sources" / made[2]["path"]
        other.write_bytes((home / "theirs/sources" / made[1]["path"]).read_bytes())
        make("merge", home / "base", home / "ours", home / "theirs", home / "one")
        make("merge", home / "base", home / "theirs", home / "ours", home / "two")
        tree = lambda d: {str(f.relative_to(d)): f.read_bytes() for f in d.rglob("*") if f.is_file()}
        assert tree(home / "one") == tree(home / "two")
        # The merge opens, and its packs are complete.
        make("sync", home / "one")
        # The words of the guide, with short names.
        run(assets, "merge", "base", "ours", "theirs", "merged", cwd=home)
        assert json.loads((home / "merged/project.json").read_text()) == json.loads((home / "two/project.json").read_text())
        make("export", home / "one", home / "packs")
        assert (home / "packs/index.json").exists()
        # Now both have another version of the same sound.
        (home / "theirs/sources" / made[1]["path"]).write_bytes((home / "theirs/sources" / made[3]["path"]).read_bytes())
        was = tree(home / "ours")
        report = json.loads(make("merge", home / "base", home / "ours", home / "theirs", home / "three", status=2))
        assert [c["at"] for c in report["conflicts"]] == [f"asset/{effect}/revision"] and not (home / "three").exists() and tree(home / "ours") == was
        make("merge", home / "base", home / "ours", home / "theirs", home / "three", "--take", f"asset/{effect}/revision=theirs")
        assert tree(home / "three") == tree(home / "theirs")


with tempfile.TemporaryDirectory(prefix="framewake-merge-") as d:
    tmp = Path(d)
    want = one_file(tmp)
    a_folder(tmp, want)
    a_region_moves(tmp)
    if "--studio" in sys.argv:
        print(run("node", "studio/merge_test.mjs", tmp / "merged.json", cwd=root), end="")
    sounds(tmp)
print("Two designers: one file, a folder and two asset projects merge in both orders.")
