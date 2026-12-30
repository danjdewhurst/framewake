"""Compare the native importer with the offline Python GLB converter."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import zlib

from convert import build, chunks, convert

FIXTURES = Path(__file__).resolve().with_name("fixtures")


def glb(doc, binary):
    text = doc if isinstance(doc, bytes) else json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary += bytes(-len(binary) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28+len(text)+len(binary), len(text), b"JSON")
            + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


def containers(doc, binary):
    text = json.dumps(doc, separators=(",", ":")).encode()
    data = glb(text, binary)
    second = len(data)-len(binary)-8
    for name, offset, value in [
        ("magic", 0, b"GLTF"), ("version", 4, b"\x01"), ("total length", 8, bytes(4)),
        ("JSON length", 12, b"\xff"*4), ("JSON tag", 16, b"JUNK"),
        ("BIN length", second, bytes(4)), ("BIN tag", second+4, b"DATA"),
    ]:
        yield name, data[:offset]+value+data[offset+len(value):], False
    yield "short header", data[:11], False
    yield "truncated BIN", data[:-1], False
    yield "JSON limit", glb(text.ljust(65536), binary), True
    yield "oversize JSON", glb(text.ljust(65537), binary), False
    for size in (524288, 524292):
        large = deepcopy(doc)
        length = size - 28 - 65536
        large["buffers"][0]["byteLength"] = length
        yield f"GLB size {size}", glb(json.dumps(large).encode().ljust(65536),
                                     binary.ljust(length, b"\0")), size == 524288
    padded = deepcopy(doc)
    padded["buffers"][0]["byteLength"] += 1
    yield "three padding bytes", glb(padded, binary+b"x"), True
    yield "nonzero padding", glb(padded, binary+b"xx"), False
    yield "four padding bytes", glb(doc, binary+bytes(4)), False
    yield "array root", glb(b"[]", binary), False
    yield "second value", glb(text+b"{}", binary), False
    for name, old, new, valid in [
        ("escaped key", b'"scene"', br'"scen\u0065"', True),
        ("duplicate key", b'"scene":0', b'"scene":0,"scene":0', False),
        ("nested duplicate", b'"fw_id":10', br'"fw_id":10,"fw_\u0069d":10', False),
        ("invalid UTF-8", b"Deck", b"\xff", False),
        ("trailing comma", b'"fw_id":10', b'"fw_id":10,', False),
        ("leading zero", b'"fw_id":10', b'"fw_id":010', False),
        ("nonfinite hint", b'"metallicFactor":0', b'"metallicFactor":NaN', False),
    ]:
        assert old in text
        yield name, glb(text.replace(old, new, 1), binary), valid


def fields(doc, binary):
    # Paths refer to original.glb. Change one field per case.
    primitive = "meshes.0.primitives.0."
    texture = "materials.0.pbrMetallicRoughness."
    color = "materials.1.pbrMetallicRoughness.baseColorFactor"
    for valid, edits in [
        (True, [
            ("scenes.0.nodes", [8, 7, 6, 0]), ("nodes.0.extras.fw_id", 2147483647),
            ("nodes.0.translation", [0.00005, -0.00015, 32]),
            ("nodes.0.scale", [-.01, .01, .01]), ("nodes.0.rotation", [0, 0, 0, .999996]),
            ("nodes.8.scale", [-1, 1, 1]), ("materials.1", {}),
            (color, [0, .0031308, 1, 1]), (texture+"baseColorFactor", [1]*4),
            (primitive+"mode", 4), ("nodes.0.name", 'é "deck" 🌊'),
        ]),
        (False, [
            ("asset.version", "1.0"), ("extensionsUsed", []), ("buffers.0.uri", "deck.bin"),
            ("buffers.0.byteLength", len(binary)+1), ("bufferViews.0.buffer", 1),
            ("bufferViews.0.byteOffset", 2), ("bufferViews.0.byteLength", len(binary)+1),
            ("bufferViews.0.byteStride", 12), ("bufferViews.0.byteLength", 284),
            ("accessors.0.sparse", {}), ("accessors.0.bufferView", -1),
            ("accessors.0.count", 257), ("accessors.0.type", "VEC2"),
            ("accessors.3.componentType", 5125), ("accessors.0.count", 24.0),
            ("accessors", doc["accessors"]+[doc["accessors"][0]]),
            (primitive+"attributes.POSITION", len(doc["accessors"])),
            (primitive+"attributes.COLOR_0", 0), (primitive+"mode", 5),
            (primitive+"material", -1), ("meshes.0.primitives", []),
            ("materials.0.alphaMode", "OPAQUE"), (color, [1, 1, 1, .999999]),
            (color, [1.000001, 0, 0, 1]), (texture+"baseColorFactor", [1, 0, 1, 1]),
            (texture+"baseColorTexture.index", 1), ("images.0.mimeType", "image/jpeg"),
            ("images.0.uri", "grid.png"), ("textures.0.source", 1), ("textures.0.sampler", False),
            ("samplers.0.magFilter", 9729), ("samplers.0.minFilter", 9987),
            ("scene", False), ("scenes", doc["scenes"]*2), ("scenes.0.nodes", [0, 6, 8]),
            ("scenes.0.nodes", [0, 6, 7, 8, 1]), ("nodes.6.children", [2, 5, 6]),
            ("nodes.6.children", [2, 5, 9]), ("nodes.6.children", {}),
            ("nodes.0.mesh", 5), ("nodes.0.extras", {}), ("nodes.0.extras.fw_id", 90),
            ("nodes.0.extras.fw_id", 0), ("nodes.0.extras.fw_id", 2147483648),
            ("nodes.0.extras.fw_id", True), ("nodes.0.matrix", []),
            ("nodes.0.translation", [0, 0]), ("nodes.0.translation", [32.000001, 0, 0]),
            ("nodes.6.scale", [32, 32, 32]), ("nodes.0.rotation", [0, 0, 0, .999994]),
            ("nodes.0.scale", [0, 1, 1]), ("nodes.0.scale", [.0099, .01, .01]),
            ("nodes.8.extras.collision", 1), ("nodes.8.extras", {"fw_id": 90}),
            ("nodes.0.extras.collision", True), ("nodes.8.rotation", [0, .6, 0, .8]),
        ]),
    ]:
        for path, value in edits:
            changed = deepcopy(doc)
            *parents, key = path.split(".")
            obj = changed
            for part in parents:
                obj = obj[int(part) if isinstance(obj, list) else part]
            obj[int(key) if isinstance(obj, list) else key] = value
            yield f"{path} = {str(value)[:50]}", glb(changed, binary), valid


def limits(doc, binary):
    for key, cap in [("materials", 16), ("meshes", 16), ("bufferViews", 65)]:
        changed = deepcopy(doc)
        items = changed[key]
        items.extend([items[0]]*(cap-len(items)))
        yield f"{cap} {key}", glb(changed, binary), True
        items.append(items[0])
        yield f"{cap+1} {key}", glb(changed, binary), False

    # Wrap the deck in identity parents without increasing the draw count.
    changed = deepcopy(doc)
    nodes = changed["nodes"]
    roots = changed["scenes"][0]["nodes"]
    while len(nodes) < 65:
        nodes.append({"extras": {"fw_id": 100+len(nodes)}, "children": [roots[0]]})
        roots[0] = len(nodes)-1
        if len(nodes) >= 64:
            yield f"{len(nodes)} nodes", glb(changed, binary), len(nodes) == 64

    changed = deepcopy(doc)
    changed["nodes"] = [changed["nodes"][8], changed["nodes"][0]]
    changed["scenes"][0]["nodes"] = [0, 1]
    yield "two nodes", glb(changed, binary), True
    changed["nodes"][1] = {"extras": {"fw_id": 10}, "children": [0]}
    changed["scenes"][0]["nodes"] = [1]
    yield "no draws", glb(changed, binary), False


def geometry(doc, binary):
    views = doc["bufferViews"]
    # The first two triangles share a diagonal. The support uses the same indices.
    for name, view, offset, fmt, values, valid in [
        ("position limit", 0, 0, "f", (16,), True),
        ("outside position", 0, 0, "f", (16.000002,), False),
        ("NaN", 0, 0, "f", (float("nan"),), False),
        ("nonunit normal", 1, 0, "3f", (0, 0, .999), False),
        ("UV outside", 2, 0, "f", (-.000001,), False),
        ("index past end", 3, 0, "H", (24,), False),
        ("repeated index", 3, 0, "H", (5,), False),
        ("collinear", 0, 5*12, "3f", (-.5, 0, 0), False),
        ("collapsed on grid", 0, 5*12, "3f", (-.49999, 0, 0), False),
        ("ninth support point", 15, 0, "f", (0,), False),
        ("shared edge", 3, 6, "3H", (2, 5, 8), False),
        ("missing face", 3, 12, "6H", (2, 5, 11, 2, 11, 8), False),
    ]:
        data = bytearray(binary)
        struct.pack_into("<"+fmt, data, views[view]["byteOffset"]+offset, *values)
        yield name, glb(doc, bytes(data)), valid

    # Widen the support to ±1 locally. The bound applies before rounding to 36,000/m.
    data = bytearray(binary)
    start = views[15]["byteOffset"]
    for offset in range(start, start+views[15]["byteLength"], 12):
        x, = struct.unpack_from("<f", data, offset)
        struct.pack_into("<f", data, offset, 2*x)
    changed = deepcopy(doc)
    changed["nodes"][8]["translation"] = [32, 0, 0]
    for scale in (18, 18.000001):
        changed["nodes"][8]["scale"] = [scale, 1, 1]
        yield f"collision scale {scale}", glb(changed, bytes(data)), scale == 18

    # Keep every accessor referenced when removing the deck's UVs.
    changed = deepcopy(doc)
    attrs = changed["meshes"][0]["primitives"][0]["attributes"]
    changed["meshes"][4]["primitives"][0]["attributes"]["TEXCOORD_0"] = attrs.pop("TEXCOORD_0")
    changed["accessors"].pop()
    yield "textured without UV", glb(changed, binary), False
    changed["meshes"][0]["primitives"][0]["material"] = 1
    yield "solid without UV", glb(changed, binary), True

    for count in (256, 257):
        changed = deepcopy(doc)
        data = binary
        for index, width in enumerate((12, 12, 8)):
            start = views[index]["byteOffset"]
            changed["accessors"][index]["count"] = count
            changed["bufferViews"][index].update(byteOffset=len(data), byteLength=count*width)
            data += binary[start:start+width*24] + binary[start:start+width]*(count-24)
        changed["buffers"][0]["byteLength"] = len(data)
        yield f"{count} vertices", glb(changed, data), count == 256

    for index, count, width in [(1, 23, 12), (3, 35, 2)]:
        changed = deepcopy(doc)
        changed["accessors"][index]["count"] = count
        changed["bufferViews"][index]["byteLength"] = count*width
        yield f"short accessor {index}", glb(changed, binary), False

    # Six other draws submit 72 triangles. Extend the pointer's private index view.
    for total in (256, 257):
        changed = deepcopy(doc)
        start = views[14]["byteOffset"]
        indices = binary[start:start+6]*(total-72)
        changed["accessors"][13]["count"] = len(indices)//2
        changed["bufferViews"][14].update(byteOffset=len(binary), byteLength=len(indices))
        changed["buffers"][0]["byteLength"] += len(indices)
        yield f"{total} triangles", glb(changed, binary+indices), total == 256


def textures(doc, binary):
    def chunk(tag, payload):
        return struct.pack(">I", len(payload))+tag+payload+struct.pack(">I", zlib.crc32(tag+payload))

    signature = b"\x89PNG\r\n\x1a\n"
    header = struct.pack(">IIBBBBB", 32, 32, 8, 2, 0, 0, 0)
    prefix = signature+chunk(b"IHDR", header)
    rows = (b"\0"+bytes(range(96)))*32
    stream = zlib.compress(rows)
    end = chunk(b"IEND", b"")
    body = chunk(b"IDAT", stream)+end
    png = prefix+body
    for name, data, valid in [
        ("new pixels", png, True), ("signature", png[1:], False),
        ("CRC", png[:-1]+bytes([png[-1]^1]), False),
        ("wrong width", signature+chunk(b"IHDR", bytes(4)+header[4:])+body, False),
        ("extra chunk", prefix+chunk(b"tEXt", b"")+body, False),
        ("filter", prefix+chunk(b"IDAT", zlib.compress(b"\1"+rows[1:]))+end, False),
        ("excess pixels", prefix+chunk(b"IDAT", zlib.compress(rows+b"x"))+end, False),
        ("short stream", prefix+chunk(b"IDAT", stream[:-1])+end, False),
        ("second stream", prefix+chunk(b"IDAT", stream*2)+end, False),
        ("trailing bytes", png+b"x", False),
    ]:
        changed = deepcopy(doc)
        changed["bufferViews"][4].update(byteOffset=len(binary), byteLength=len(data))
        changed["buffers"][0]["byteLength"] += len(data)
        yield name, glb(changed, binary+data), valid


def cases():
    pins = {name: digest for digest, name in
            (line.split() for line in (FIXTURES/"SHA256SUMS").read_text().splitlines())}
    for stem in ("original", "visual", "trial", "beacon"):
        data = (FIXTURES/(stem+".glb")).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pins[stem+".glb"], stem
        assert hashlib.sha256(convert(*chunks(data))).hexdigest() == pins[stem+".pack"], stem
        yield stem, data, True

    doc, binary = chunks((FIXTURES/"original.glb").read_bytes())
    # A child X translation of 1 + 0.00005 - 1 must land exactly on
    # the half-unit tie. Sequential addition changes the packed word.
    cancellation = deepcopy(doc)
    cancellation["nodes"][6].update(translation=[0, 0, 0], rotation=[.5, .5, 0, .7071067811865476])
    cancellation["nodes"][2]["translation"] = [2, .0001, -1.414213562373095]
    assert struct.unpack_from("<i", convert(cancellation, binary), 4*(1035+14+5)) == (0,)
    yield "parent cancellation", glb(cancellation, binary), True
    yield from containers(doc, binary)
    yield from fields(doc, binary)
    yield from limits(doc, binary)
    yield from geometry(doc, binary)
    yield from textures(doc, binary)


def expected_report(source):
    # The reference uses tuples for collision bounds. JSON represents them as arrays.
    return json.loads(json.dumps(build(source)))


def snapshot(folder):
    # Include file identities to catch replacements even when the bytes match.
    state = {}
    for path in folder.rglob("*"):
        info = path.lstat()
        data = None
        if path.is_symlink():
            data = path.readlink()
        elif path.is_file():
            data = path.read_bytes()
        state[path] = info.st_mode, info.st_ino, data
    return state


def check(exe, folder, framewake=False):
    command = [exe, "assets", "glb"] if framewake else [exe]
    env = dict(os.environ, PATH="")

    def invoke(*args, stdout=subprocess.PIPE, preexec_fn=None):
        return subprocess.run([*command, *args], cwd=folder, stdout=stdout, stderr=subprocess.PIPE,
                              timeout=10, env=env, preexec_fn=preexec_fn)

    def run(*args, reject=False, preexec_fn=None):
        unchanged = reject or args[0] in ("check", "-h", "--help")
        if unchanged:
            before = snapshot(folder)
        result = invoke(*args, preexec_fn=preexec_fn)
        if reject:
            assert result.returncode == 1 and result.stderr.strip() and not result.stdout, result
        else:
            assert result.returncode == 0 and not result.stderr, result
        if unchanged:
            assert snapshot(folder) == before, args
        return result.stdout

    name = "framewake assets glb" if framewake else "glb"
    usage = f"Usage: {name} check SOURCE.glb | build SOURCE.glb OUTPUT.pack | reimport SOURCE.glb OUTPUT.pack | pack SOURCE.glb"
    if not framewake:
        usage += " | SOURCE.glb OUTPUT.pack"
    for flag in ("-h", "--help"):
        assert run(flag) == (usage+"\n").encode(), flag

    target = folder/"active asset.pack"
    source = folder/"test asset.glb"
    accepted = rejected = 0
    for name, data, valid in cases():
        try:
            expected = convert(*chunks(data))
        except (KeyError, TypeError, ValueError, zlib.error) as error:
            if valid:
                raise AssertionError(f"{name}: reference rejected valid input") from error
            expected = b""
        else:
            assert valid, f"{name}: reference accepted invalid input"
        source.write_bytes(data)
        before = snapshot(folder)
        result = invoke("pack", source)
        assert result.returncode == (0 if valid else 1), (name, result.returncode, result.stderr[:300])
        if result.stdout != expected:
            offset = next((i for i, (a, b) in enumerate(zip(expected, result.stdout)) if a != b),
                          min(len(expected), len(result.stdout)))
            raise AssertionError(f"{name}: mismatch at byte {offset}, expected {len(expected)} bytes, "
                                 f"got {len(result.stdout)}")
        assert snapshot(folder) == before, name
        if valid:
            report = run("check", source)
            assert json.loads(report) == expected_report(source), name
            assert run("build", source, target) == report, name
            assert target.read_bytes() == expected and source.read_bytes() == data, name
            assert set(folder.iterdir()) == {source, target}, name
            accepted += 1
        else:
            assert result.stderr.strip(), f"{name}: missing diagnostic"
            rejected += 1
    print(f"Pack and report parity passed for {accepted} conversions and {rejected} pack rejections")

    original = (FIXTURES/"original.glb").read_bytes()
    source.write_bytes(original)
    expected = convert(*chunks(original))
    if sys.platform == "linux":
        # Report output can fail after the new pack has replaced the old one.
        target.write_bytes(b"previous")
        with open("/dev/full", "wb") as full:
            result = invoke("build", source, target, stdout=full)
        assert result.returncode == 2 and result.stderr.strip(), result
        assert target.read_bytes() == expected and source.read_bytes() == original

    target.write_bytes(b"previous")
    if framewake:
        # A valid file in command position must never activate standalone publication.
        run(source.name, target, reject=True)
        run(source.name, "new.pack", reject=True)
    else:
        assert not run(source, target)
        assert target.read_bytes() == expected and source.read_bytes() == original
        named_pack = source.rename(folder/"pack")
        target.write_bytes(b"previous")
        assert not run("./pack", target)
        assert target.read_bytes() == expected and named_pack.read_bytes() == original
        named_pack.rename(source)
    assert set(folder.iterdir()) == {source, target}

    # Use different bytes so a failed build cannot silently republish the same pack.
    source.write_bytes((FIXTURES/"beacon.glb").read_bytes())
    bad = folder/"broken.glb"
    bad.write_bytes(original[:-1])
    missing = folder/"missing"
    for args in [(), ("check",), ("pack",), ("build", source), (source,),
                 ("check", source, target), ("pack", source, target),
                 ("build", source, target, "extra"), ("unknown", source, target),
                 ("check", bad), ("build", bad, target), (bad, target),
                 ("check", missing), ("check", folder), ("build", source, folder),
                 ("build", source, missing/target.name), (source, source/".."/target.name),
                 ("build", source, source), (source, ""), ("build", source, ""),
                 ("build", source, source/".."/target.name)]:
        run(*args, reject=True)
    for suffix in ("/", "/.", "/.."):
        run("check", str(source)+suffix, reject=True)
        run("build", source, str(target)+suffix, reject=True)
        run(source, str(target)+suffix, reject=True)

    if os.name == "posix":
        # A lossy UTF-8 conversion would operate on the other file.
        raw = os.fsencode(folder)+b"/deck-\xff"
        replacement = folder/os.fsdecode(b"deck-\xef\xbf\xbd")
        replacement.write_bytes(original)
        Path(os.fsdecode(raw)).write_bytes(b"raw")
        run("build", source, raw, reject=True)
        run(source, raw, reject=True)
        run("check", raw, reject=True)
        assert json.loads(run("check", replacement)) == expected_report(replacement)

        alias = folder/"alias.pack"
        os.link(source, alias)
        run("build", source, alias, reject=True)
        link = folder/"link.pack"
        link.symlink_to(target)
        run("build", source, link, reject=True)
        run(source, link, reject=True)
        dangling = folder/"dangling.pack"
        dangling.symlink_to(missing)
        run("build", source, dangling, reject=True)
        fifo = folder/"pipe"
        os.mkfifo(fifo)
        run("check", fifo, reject=True)
        run("build", source, fifo, reject=True)

        # Follow the link before "..". Lexical normalization would overwrite target.
        nested = folder/"nested"
        (nested/"child").mkdir(parents=True)
        via = folder/"via"
        via.symlink_to(nested/"child", target_is_directory=True)
        before = snapshot(folder)
        assert json.loads(run("build", source, via/".."/target.name)) == expected_report(source)
        assert (nested/target.name).read_bytes() == convert(*chunks(source.read_bytes()))
        (nested/target.name).unlink()
        assert snapshot(folder) == before

        import resource
        if hasattr(resource, "RLIMIT_FSIZE") and hasattr(signal, "SIGXFSZ"):
            # Only the child gets the limit. Ignore SIGXFSZ so write returns EFBIG.
            def limit_output():
                signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
                resource.setrlimit(resource.RLIMIT_FSIZE, (512, 512))

            run("build", source, target, reject=True, preexec_fn=limit_output)
    print("Native CLI, aliases and publication checks passed")
    reimport(run, folder / "updates")


def reimport(run, folder):
    folder.mkdir()
    source = folder / "parcel.glb"
    target = folder / "active parcel.pack"
    original, visual, trial = [(FIXTURES / (name + ".glb")).read_bytes()
                               for name in ("original", "visual", "trial")]

    def update(status, previous=None):
        incoming = target.read_bytes() if target.exists() else None
        data = source.read_bytes()
        output = convert(*chunks(data))
        report = json.loads(run("reimport", source, target))
        assert report["status"] == status, report
        assert report["collision"] == ("new" if incoming is None else
                                       "same" if output[8:36] == incoming[8:36] else "changed")
        assert target.read_bytes() == output and source.read_bytes() == data
        for key, content in (("source", data), ("pack", output)):
            assert report[key] == {"bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
        if previous is None:
            assert report["backup"] == ""
        else:
            backup = Path(report["backup"])
            assert backup == Path(f"{target}.{hashlib.sha256(previous).hexdigest()}.pack")
            assert backup.read_bytes() == previous
        return output

    source.write_bytes(original)
    first = update("created")
    before = snapshot(folder)
    update("cached")
    assert snapshot(folder) == before
    timestamp = source.stat().st_mtime_ns
    assert len(visual) == len(original)
    source.write_bytes(visual)
    os.utime(source, ns=(timestamp, timestamp))
    backup = Path(f"{target}.{hashlib.sha256(first).hexdigest()}.pack")
    backup.write_bytes(b"occupied")
    run("reimport", source, target, reject=True)
    backup.unlink()
    if os.name == "posix":
        os.link(target, backup)
        run("reimport", source, target, reject=True)
        backup.unlink()
        backup.symlink_to(target)
        run("reimport", source, target, reject=True)
        backup.unlink()
        link = folder / "linked.pack"
        link.symlink_to(target)
        run("reimport", source, link, reject=True)
        os.link(source, folder / "alias.pack")
        run("reimport", source, folder / "alias.pack", reject=True)
    if sys.platform == "linux":
        import resource

        def limit_output():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (512, 512))

        # A failed backup write must leave the directory unchanged.
        run("reimport", source, target, reject=True, preexec_fn=limit_output)
        # Allow the backup and receipt, then fail the larger active write.
        def limit_replacement():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (len(first), len(first)))

        source.write_bytes((FIXTURES / "beacon.glb").read_bytes())
        assert len(convert(*chunks(source.read_bytes()))) > len(first)
        run("reimport", source, target, reject=True, preexec_fn=limit_replacement)
        source.write_bytes(visual)
    alias = folder / "previous.pack"
    if os.name == "posix":
        os.link(target, alias)
    second = update("updated", first)
    if os.name == "posix":
        alias.write_bytes(b"external change")
        assert backup.read_bytes() == first
        alias.unlink()
    assert second != first
    source.write_bytes(original)
    update("updated", second)
    source.write_bytes(visual)
    update("updated", first)
    assert backup.read_bytes() == first

    # Changes to authoring metadata can leave the emitted FWA1 bytes intact.
    doc, binary = chunks(visual)
    doc["nodes"][0]["name"] = "new display name"
    source.write_bytes(glb(doc, binary))
    identity = target.stat().st_ino
    assert update("unchanged") == second and target.stat().st_ino == identity
    update("cached")
    receipt = Path(f"{target}.glb-v1-{hashlib.sha256(source.read_bytes()).hexdigest()}")
    receipt.write_bytes(b"damaged")
    run("reimport", source, target, reject=True)
    receipt.unlink()
    if os.name == "posix":
        receipt.symlink_to(source)
        run("reimport", source, target, reject=True)
        receipt.unlink()
    update("unchanged")
    # A matching source alone is insufficient to trust the pack.
    damaged = second[:-1] + bytes([second[-1] ^ 1])
    target.write_bytes(damaged)
    update("updated", damaged)
    source.write_bytes(trial[:-1])
    run("reimport", source, target, reject=True)
    source.write_bytes(trial)
    if sys.platform == "linux":
        # The existing rollback file must survive the failed write too.
        run("reimport", source, target, reject=True, preexec_fn=limit_output)
    last = update("updated", second)
    assert first != last and second != last and backup.read_bytes() == first
    target.write_bytes(last[:-4])
    run("reimport", source, target, reject=True)
    target.unlink()
    update("created")
    print("Incremental reimport, rollback, content changes and failed publication passed")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--framewake", action="store_true", help="invoke EXECUTABLE assets glb")
    parser.add_argument("executable", type=Path, metavar="EXECUTABLE")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check(args.executable.resolve(strict=True), Path(tmp).resolve(), args.framewake)
