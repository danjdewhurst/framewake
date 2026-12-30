"""Black-box checks for the native Studio observation tool."""
from pathlib import Path
from struct import pack, unpack_from
import subprocess
import sys
from zlib import crc32


root = Path(sys.argv[1])
tool, changed = root/"studio-evidence", root/"changed"


def run(exe, *args, code=0):
    files = {p: p.read_bytes() for p in args if isinstance(p, Path) and p.is_file()}
    result = subprocess.run([exe, *args], capture_output=True, timeout=20)
    for path, contents in files.items():
        assert path.read_bytes() == contents, path
    assert result.returncode == code, (result.returncode, args, result.stderr, result.stdout)
    if code == 2:
        assert result.stderr and not result.stdout
    return result.stdout.decode()


def recipe(controls, grace):
    return [0x31535746, 1, grace, 0, 0, -200, 0, 0, 0, -1800, 200, 0,
            len(controls), 0, *controls]


def project(a,b=()):
    data = [0x31455746,len(a),len(b),0,*a,*b]
    return pack(f"<{len(data)}i",*data)


def write(name, data):
    path = root/name
    path.write_bytes(data)
    return path


def seal(data):
    return data+pack("<I",crc32(data))


def replace(data, at, word):
    return seal(data[:at]+pack("<I",word)+data[at+4:-4])


def capture(name, content):
    src = write(name+".fws",content)
    dst = root/(name+".sobs")
    run(tool,"capture",src,dst)
    saved = dst.read_bytes()
    assert unpack_from("<4sIII",saved)==(b"SOBS",1,72,len(content))
    assert saved[80:80+len(content)]==content and saved==seal(saved[:-4])
    assert "matched all 72 words" in run(tool,"compare",dst)
    return src,dst


a, b = recipe([0,16,0,0],3), recipe([0,16,0,0],5)
content = project(a,b)
src, dst = capture("paired",content)
saved = dst.read_bytes()
run(tool,"capture",src,dst,code=2)
run(tool,"capture",src,src,code=2)
second = root/"repeat.sobs"
run(tool,"capture",src,second)
assert second.read_bytes()==saved

# Only the second build changes the five-grace-tick launch speed.
report = run(changed,"compare",dst,code=1)
assert "Original 0..4 matched" in report
assert "Trial 0..4 first change at boundary 2 (input 1), field=actor.bounds.lo.y, recorded=3540, current=3541" in report
other = root/"changed.sobs"
run(changed,"capture",src,other)
assert saved[16:80] != other.read_bytes()[16:80]
assert "recorded=3541, current=3540" in run(tool,"compare",other,code=1)

first = 80+len(content)
# A single field differs only at spawn. Matching final rows cannot hide it.
early = replace(saved,first+4*24,(-144001)&0xffffffff)
assert "boundary 0 (spawn), field=body[1].bounds.lo.x" in run(tool,"compare",write("early",early),code=1)
# A centred plate lifts the original bridge. The trial misses its
# offset plate and falls on boundary 99, before the original ends.
crossing = recipe([4]*100,3)
crossing[5] = 0
_, fallen = capture("fallen",project(crossing,recipe([4]*99,3)))
short = fallen.read_bytes()
last = len(short)-4-72*4
assert unpack_from("<3i", short, last) == (99,99,1)
for invalid in [
    replace(short,last+4*2,0),  # Active trial with a missing suffix.
    replace(saved,first+4*3,3), replace(saved,first+4*4,6),
    replace(saved,first+4*6,0), replace(saved,first+4*7,0),
    replace(saved,first+4*5,3),  # Undefined jump code at spawn.
    replace(early,len(early)-4-72*4+4*5,3),  # Malformed after a divergence.
    b"", saved[:-1], saved+b"!", saved[:-1]+bytes([saved[-1]^1]),
    seal(saved[:-8]), seal(saved[:-4]+bytes(4)), replace(saved,4,2),
    replace(saved,8,71), replace(saved,12,0xffffffff), replace(saved,80,0),
    replace(early,len(early)-4-72*4,3),  # Bad last row after a real difference.
    replace(saved,first+4*9,31), replace(saved,first+4*2,1),
]:
    run(tool,"compare",write("invalid",invalid),code=2)

for invalid in [content[:-4],content+bytes(4),project(a,recipe([0],5)),
                project(a,recipe([0,0,0,0],5)),project(recipe([32],3)),
                project(recipe([0]*18001,3))]:
    run(tool,"capture",write("invalid",invalid),root/"refused",code=2)
    assert not (root/"refused").exists()

capture("empty",project(recipe([],3)))
capture("limit",project(recipe([0]*18000,3),recipe([0]*18000,5)))
print("Studio evidence matched, found the changed trial at boundary 2 and rejected incomplete captures")
