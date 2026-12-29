"""Exercise the public commands without Blender or Blood."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from convert import build

if not __debug__:
    raise SystemExit("Tests require assertions. Disable Python optimization.")

script = Path(__file__).resolve().with_name("convert.py")
fixtures = script.with_name("fixtures")


def run(*args, fails=None):
    result = subprocess.run([sys.executable, "-I", "-B", script, *args],
                            text=True, capture_output=True, timeout=10)
    if fails is not None:
        assert result.returncode and not result.stdout and fails in result.stderr, result
        assert "Traceback" not in result.stderr, result
    else:
        assert not result.returncode and not result.stderr, result
    return result.stdout


def check(folder):
    # The three parcel pack hashes predate the change of Blender version.
    expected = {name: digest for digest, name in
                (line.split() for line in (fixtures/"SHA256SUMS").read_text().splitlines())}
    for stem in ("original", "visual", "trial", "beacon"):
        glb, packed = fixtures/(stem+".glb"), folder/(stem+".pack")
        run(glb, packed)
        for path in (glb, packed):
            assert hashlib.sha256(path.read_bytes()).hexdigest() == expected[path.name], path
    assert hashlib.sha256((fixtures/"grid.png").read_bytes()).hexdigest() == expected["grid.png"]

    source, target = folder/"my deck.glb", folder/"active.pack"
    original = (fixtures/"original.glb").read_bytes()
    source.write_bytes(original)
    target.write_bytes(b"previous")
    report = json.loads(run("check", source))
    assert target.read_bytes() == b"previous"
    assert report == json.loads(run("build", source, target))
    assert report["source"] == {"bytes": len(original), "sha256": hashlib.sha256(original).hexdigest()}
    data = target.read_bytes()
    assert report["pack"] == {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    assert report["node_ids"] == [10, 20, 21, 22, 31, 32, 33, 40, 90]
    assert report["draw_ids"] == [10, 21, 22, 31, 32, 33, 40]
    assert report["meshes"] == 4 and report["vertices"] == 96
    assert report["submitted_triangles"] == 84 and report["textured_draws"] == 1
    assert report["collision"] == {"id": 90, "units_per_metre": 36000,
                                   "min": [-140400, -18000, -104400], "max": [140400, 0, 104400]}
    assert not run(source, target) and target.read_bytes() == data
    # The Blender 5.2.6 Linear export differs only in these two filters.
    linear = folder/"linear.glb"
    linear.write_bytes(original.replace(b'"magFilter":9728', b'"magFilter":9729')
                               .replace(b'"minFilter":9984', b'"minFilter":9987'))
    run("check", linear, fails="interpolation to Closest")
    run("build", linear, target, fails="interpolation to Closest")
    assert target.read_bytes() == data
    beacon = json.loads(run("check", fixtures/"beacon.glb"))
    assert beacon["meshes"] == 11 and beacon["vertices"] == 336
    assert beacon["submitted_triangles"] == 250 and beacon["textured_draws"] == 0
    assert beacon["pack"]["bytes"] == 18156 and len(beacon["draw_ids"]) == 17

    alias = folder/"hardlink.pack"
    alias.hardlink_to(source)
    symlink = folder/"alias.pack"
    symlink.symlink_to(target)
    run("build", source, source, fails="aliases")
    run("build", source, alias, fails="aliases")
    run(source, symlink, fails="symbolic link")
    run("build", source, folder, fails="regular output")
    run("build", source, folder/"missing"/"out.pack", fails="Cannot convert")
    other = fixtures/"visual.glb"
    invalid = source/".."/target.name
    run("build", other, invalid, fails="output parent")
    run(other, invalid, fails="output parent")
    assert target.read_bytes() == data
    for suffix in ("/", "/.", "/.."):
        run("check", str(source)+suffix, fails="file path")
        run("build", other, str(target)+suffix, fails="file path")
        run(other, str(target)+suffix, fails="file path")
        assert target.read_bytes() == data
    run("check", folder/"missing", fails="regular GLB")
    run("build", source, fails="Usage")
    run(fails="Usage")
    assert symlink.is_symlink() and alias.samefile(source) and source.read_bytes() == original
    assert target.read_bytes() == data

    bad = folder/"broken.glb"
    bad.write_bytes(original.replace(b'"fw_id"', b'"fw_no"', 1))
    run("check", bad, fails="fw_no")
    run("build", bad, target, fails="fw_no")
    bad.write_bytes(original[:-1])
    run(bad, target, fails="length")
    assert target.read_bytes() == data

    # Fail after staging valid, different content. The old file must survive.
    names = set(folder.iterdir())
    for hook in ("tempfile.NamedTemporaryFile", "pathlib.Path.replace"):
        with patch(hook, side_effect=OSError("no space")):
            try:
                build(other, target)
            except OSError as error:
                assert str(error) == "no space"
            else:
                raise AssertionError(hook)
        assert target.read_bytes() == data and set(folder.iterdir()) == names
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream, \
         patch("tempfile.NamedTemporaryFile", return_value=stream), \
         patch.object(stream, "write", return_value=8):
        try:
            build(other, target)
        except ValueError as error:
            assert str(error) == "short write"
        else:
            raise AssertionError("short write")
    assert target.read_bytes() == data and set(folder.iterdir()) == names

    # A lexical collapse of "link/.." would use folder instead of nested.
    nested = folder/"nested"
    (nested/"child").mkdir(parents=True)
    link = folder/"link"
    link.symlink_to(nested/"child", target_is_directory=True)
    real_temp = tempfile.NamedTemporaryFile
    with patch("tempfile.NamedTemporaryFile", wraps=real_temp) as staging:
        build(source, link/".."/target.name)
        assert staging.call_args.kwargs["dir"] == nested.resolve()
    assert (nested/target.name).read_bytes() == data
    assert target.read_bytes() == data


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
    print("Offline check, build, legacy command, source aliases and publication failures passed")
