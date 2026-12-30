"""Independent Linux test loader, HTML packager and compatibility commands."""
import base64
import ctypes as c
import os
from pathlib import Path
import sys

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


def bundle(out):
    page = Path(__file__).with_name("page.html").read_text()
    for key, name in [("WASM", "view.wasm"), ("ORIGINAL", "original.pack"), ("VISUAL", "visual.pack")]:
        page = page.replace("@"+key+"@", base64.b64encode((out / name).read_bytes()).decode())
    (out / "deck.html").write_text(page)


def main(args):
    if len(args) >= 2 and not args[1]:
        raise ValueError("expected a nonempty build directory")
    if len(args) == 2 and args[0] == "bundle":
        bundle(Path(args[1]))
    elif (len(args) == 4 and args[0] == "preview") or (len(args) == 2 and args[0] == "offline"):
        # Require a local build even if the directory is ".".
        tool = (Path(args[1]) / "preview").absolute()
        if not tool.is_file():
            raise ValueError(f"build the Blood previewer first with bash preview.sh {tool}")
        paths = args[2:] if args[0] == "preview" else args[1:]
        os.execv(tool, [tool, args[0], *paths])
    else:
        sys.exit("Usage: host.py (offline|bundle) DIR | preview DIR SOURCE.pack NEW.png")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError) as error:
        sys.exit(f"Cannot {sys.argv[1]}: {error}")
