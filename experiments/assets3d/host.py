"""Native Linux loader and HTML packager. Python standard library only."""
import base64
import ctypes as c
import os
from pathlib import Path
import struct
import sys
import zlib

PIXELS = 640*448
WORDS = 47037


def pack(path):
    with path.open("rb") as stream:
        raw = stream.read(4*WORDS+1)
    if not raw or len(raw) % 4 or len(raw) > 4*WORDS:
        raise ValueError("expected aligned FWA1, at most 47037 words")
    return (c.c_int32*(len(raw)//4)).from_buffer_copy(raw)


def render(lib, live):
    image, depth = (c.c_uint32*PIXELS)(), (c.c_double*PIXELS)()
    if not lib.asset_view(live, live[1], image, PIXELS, depth, PIXELS) or lib.blood_last_trap_code():
        raise ValueError("invalid pack or more than 256 submitted triangles")
    return bytes(image)


def png(image):
    def chunk(kind, data):
        return struct.pack(">I", len(data))+kind+data+struct.pack(">I", zlib.crc32(kind+data))
    rows = b"".join(b"\0"+image[i:i+2560] for i in range(0, len(image), 2560))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 640, 448, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def load(out):
    # Keep the original directory components for OS lookup. A non-strict
    # resolve can silently strip "missing/.." and select another library.
    library = (out / "view.so").absolute()
    if not library.is_file():
        raise ValueError(f"expected the local Blood library at {library}")
    lib = c.CDLL(str(library))
    words = [c.POINTER(c.c_int32), c.c_size_t]
    lib.asset_validate.argtypes = words
    lib.asset_replace.argtypes = lib.asset_step.argtypes = words*2
    lib.asset_view.argtypes = words+[c.POINTER(c.c_uint32), c.c_size_t, c.POINTER(c.c_double), c.c_size_t]
    lib.asset_view.restype = lib.asset_step.restype = c.c_bool
    return lib


def replace(lib, live, candidate):
    code = lib.asset_replace(live, len(live), candidate, len(candidate))
    if code or lib.blood_last_trap_code():
        raise ValueError(f"rejected pack, code {code}, trap {lib.blood_last_trap_code()}")


def offline(out):
    lib = load(out)
    live = (c.c_int32*WORDS)()
    for stem in ("original", "visual"):
        replace(lib, live, pack(out / (stem + ".pack")))
        (out / (stem + ".png")).write_bytes(png(render(lib, live)))


def preview(out, source, target):
    if not source.is_file():
        raise ValueError("expected a regular FWA1 file")
    lib = load(out)
    live = (c.c_int32*WORDS)()
    replace(lib, live, pack(source))
    image = png(render(lib, live))
    # Never overwrite an artist's file, even if the preview path aliases the input.
    with target.open("xb") as stream:
        stream.write(image)


def bundle(out):
    page = Path(__file__).with_name("page.html").read_text()
    for key, name in [("WASM", "view.wasm"), ("ORIGINAL", "original.pack"), ("VISUAL", "visual.pack")]:
        page = page.replace("@"+key+"@", base64.b64encode((out / name).read_bytes()).decode())
    (out / "deck.html").write_text(page)


def main(args):
    # Path("") means the current directory, which can contain an unrelated
    # view.so. Require "." when the user wants the current directory.
    if len(args) >= 2 and not args[1]:
        raise ValueError("expected a nonempty build directory")
    if len(args) == 4 and args[0] == "preview":
        if any(os.path.basename(path) in ("", ".", "..") for path in args[2:]):
            raise ValueError("expected file paths for the pack and the new PNG")
        preview(*map(Path, args[1:]))
    elif len(args) == 2 and args[0] in ("offline", "bundle"):
        {"offline": offline, "bundle": bundle}[args[0]](Path(args[1]))
    else:
        sys.exit("Usage: host.py (offline|bundle) DIR | preview DIR SOURCE.pack NEW.png")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot {sys.argv[1]}: {error}")
