"""Compare the packaged scene editor with the native Blood library, one frame at a time."""

import ctypes as ct
import json
from pathlib import Path
import subprocess
import sys


def compare(path):
    lib = ct.CDLL(str(Path(path).resolve()))
    handle, word, flag = ct.c_uint64, ct.c_uint32, ct.c_bool
    buf = [ct.c_void_p, ct.c_size_t]

    def bind(name, result, *arguments):
        function = getattr(lib, "project_level_" + name)
        function.argtypes, function.restype = arguments, result
        return function

    open_editor = bind("open", handle, word, handle, handle, *buf)
    query = bind("query", ct.c_int32, handle, word, word, *buf)
    command = bind("command", ct.c_int32, handle, *buf)
    advance = bind("advance", ct.c_int32, handle, handle, word, word, *buf)
    paint = bind("paint", flag, handle, flag, *buf)
    close = bind("close", flag, handle)
    editor = open_editor(3, 1, 0, b"", 0)
    assert editor
    out = ct.create_string_buffer(1 << 20)
    frame = (ct.c_uint32 * (384 * 216))()

    def read(kind):
        length = query(editor, kind, 0, out, len(out))
        assert 0 < length <= len(out) and not lib.blood_last_trap_code()
        return json.loads(out[:length])

    inputs = [2] * 28 + [4] * 28 + [2] * 88 + [8] * 28 + [2] * 21
    with subprocess.Popen(["node", "studio/levels_test.mjs", "--trace"], stdout=subprocess.PIPE) as proc:
        try:
            assert read(1) == json.loads(proc.stdout.readline())
            request = json.dumps({"at": read(0)["at"], "action": "Play"}).encode()
            assert command(editor, request, len(request)) == 0
            elapsed = 0
            for tick in range(len(inputs) + 1):
                if tick:
                    end = (tick * 1_000_000_000 + 59) // 60
                    size = advance(editor, end - elapsed, inputs[tick-1], 0, out, 1024)
                    assert 0 < size <= 1024
                    small = json.loads(out[:size])
                    elapsed = end
                native = read(0)
                assert native == json.loads(proc.stdout.readline()), f"First report difference at {tick}"
                if tick:
                    assert small == {"at":native["at"], "status":native["status"], "groups":[]}, tick
                assert read(4) == [n["id"] for n in native["nodes"] if n["taken"]], tick
                assert paint(editor, False, frame, len(frame)) and not lib.blood_last_trap_code()
                assert bytes(frame) == proc.stdout.read(ct.sizeof(frame)), f"First RGBA difference at {tick}"
            assert native["status"]["mode"] == "Won" and native["status"]["tick"] == 193
            assert not proc.stdout.read(1) and proc.wait(timeout=10) == 0
        finally:
            if proc.poll() is None:
                proc.terminate()
            assert close(editor)
    print("Native and packaged Wasm match the project, full reports and every RGBA pixel at boundaries 0–193.")


if __name__ == "__main__":
    compare(sys.argv[1])
