"""Compare a built author command to the independent release inventory."""
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
tool = Path(sys.argv[1]).resolve()


def invoke(*args, cwd=root, code="ok"):
    p = subprocess.run([tool, "--json", *args], cwd=cwd, timeout=45, capture_output=True)
    result = json.loads(p.stdout)
    assert not p.stderr and result["version"] == 1 and result["code"] == code, (p, result)
    assert result["ok"] is (code == "ok") and p.returncode == int(code != "ok")
    assert not p.stdout.strip().count(b"\n")
    if not result["ok"]:
        assert result["message"] and not result["symbols"] and not result["recipes"] and not result["operations"]
    return result


inventory = runpy.run_path(str(root/"release/check_api.py"))["inventory"](root)
expected = {name: parts[:2] for name, parts in inventory.items() if parts[0] != "package"}
all_rows = invoke("search")
rows = all_rows["symbols"]
assert [s["name"] for s in rows] == sorted(expected)
for s in rows:
    assert (s["kind"], s["sig"]) == expected[s["name"]]
    assert (root/s["file"]).is_file()
for s in ("framewake.Clock", "framewake.Replay.seek", "draw.View.fill"):
    result = invoke("show", s)
    assert [row["name"] for row in result["symbols"]] == [s] and not result["recipes"]
    assert invoke("search", s.upper())["symbols"][0] == result["symbols"][0]

clock = invoke("show", "framewake.Clock.advance_hz")["symbols"][0]
assert clock["doc"] == "Schedule whole ticks at the given rate."
assert clock in invoke("search", "schedule whole ticks")["symbols"]

# Keep CRLF where the checked-out recipe uses it, just like the Blood reader.
examples = (root/"author/examples.blood").read_bytes().decode("utf-8")
blocks = re.findall(r'^test ".+?^}', examples, flags=re.M | re.S)
assert len(blocks) == len(all_rows["recipes"]) == 6
for key in ("clock", "branch", "draw", "handles", "studio-mote", "studio-crossing"):
    (block,) = [b for b in blocks if b.startswith(f'test "{key} | ')]
    result = invoke("recipe", key)
    assert not result["symbols"] and len(result["recipes"]) == 1
    entry = result["recipes"][0]
    assert entry["id"] == key and entry["source"] == block
    assert block.startswith(f'test "{key} | {entry["title"]}" {{')
    assert entry in all_rows["recipes"] and entry in invoke("search", entry["title"])["recipes"]

operations = all_rows["operations"]
assert [op["name"] for op in operations] == [
    f"wake studio {op}" for op in ("record", "inspect", "explain", "edit", "compare", "export")
]
studio = invoke("search", "WAKE STUDIO")
assert studio["operations"] == operations
assert {entry["id"] for entry in studio["recipes"]} == {"studio-mote", "studio-crossing"}
for op in operations:
    assert op["usage"] and op["description"]
    assert invoke("show", op["name"])["operations"] == [op]
    assert op in invoke("search", op["description"])["operations"]

invoke("show", code="usage")
invoke("show", "framewake.Nonexistent", code="not_found")
invoke("recipe", "../engine", code="not_found")
invoke("search", "absent\n\"symbol\"", code="not_found")
with tempfile.TemporaryDirectory() as work:
    invoke("show", "framewake.Clock", cwd=work, code="index")
    invoke("search", cwd=work, code="recipes")
    staging = Path(work)/"author"
    staging.mkdir()
    source = staging/"examples.blood"
    source.symlink_to(root/"author/examples.blood")
    invoke("recipe", "clock", cwd=work, code="recipes")
    source.unlink()
    crlf = examples.replace("\r\n", "\n").replace("\n", "\r\n")
    source.write_bytes(crlf.encode("utf-8"))
    block = invoke("recipe", "clock", cwd=work)["recipes"][0]["source"]
    assert "\r\n" in block and block in crlf
    source.write_text(examples + " " * 65536)
    invoke("recipe", "clock", cwd=work, code="recipes")
print(f"Verified {len(rows)} public symbols, {len(operations)} Studio operations, "
      f"{len(blocks)} tested recipes and error replies.")
