"""Rebuild the four subset fonts beside this file.

usage: python3 -I subset.py SOURCE_DIR OUTPUT_DIR

SOURCE_DIR holds the variable fonts named in SOURCES, from google/fonts at
commit d50d12f162efc7bde4ce60f64b03949c56c9f317. Needs fontTools 4.69.1. Games
and tests never run this script.
"""

import hashlib
from pathlib import Path
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    "latin": ("ofl/notosans/NotoSans[wdth,wght].ttf", "notosans.ttf",
              "bfb7bb691513f12e734dc346c03a03f784912432d7e3fa8e56efcf906fe86b3d"),
    "arabic": ("ofl/notosansarabic/NotoSansArabic[wdth,wght].ttf", "notosansarabic.ttf",
               "63111b5b2e074dd48cc67692e0a2726d86ee94c1c37fe8598257b7b4e87e869e"),
    "hebrew": ("ofl/notosanshebrew/NotoSansHebrew[wdth,wght].ttf", "notosanshebrew.ttf",
               "7ef36a2c3593758cdb622e1bdef4f84523e92fbc3ccc667438dd80ff54c2de88"),
    "japanese": ("ofl/notosansjp/NotoSansJP[wght].ttf", "notosansjp.ttf",
                 "c2f3b4d463500a2ddcd3849cded1fceeb9fd6d1c32e6cbecd568453ba50fc68f"),
}
FEATURES = ["ccmp", "isol", "init", "medi", "fina", "rlig", "liga", "calt", "kern", "mark", "mkmk", "locl"]


def spans(*pairs):
    return {c for first, last in pairs for c in range(first, last + 1)}


def japanese():
    """Kana, punctuation and every character of the demo's messages."""
    words = {ord(c) for c in (ROOT / "menus/demo/text/ja.json").read_text() if ord(c) >= 0x2E80}
    common = "一二三四五六七八九十人名前日月火水木金土上下左右中大小男女子山川田花空海星光夜朝昼春夏秋冬東西南北愛美優真"
    return words | {ord(c) for c in common} | spans((0x3000, 0x3002), (0x300C, 0x300F), (0x3041, 0x3096), (0x309B, 0x309C),
                                                     (0x30A1, 0x30FC)) | {ord(c) for c in "！？：（）％〜"}


CHARACTERS = {
    "latin": spans((0x20, 0x7E), (0xA0, 0x17F), (0x192, 0x192), (0x1FA, 0x21B), (0x300, 0x304), (0x306, 0x30C),
                   (0x323, 0x323), (0x326, 0x328), (0x370, 0x3FF), (0x400, 0x45F), (0x490, 0x4FF), (0x1E80, 0x1E85),
                   (0x1EA0, 0x1EF9), (0x2010, 0x2027), (0x2030, 0x203A), (0x20AC, 0x20AC), (0x2122, 0x2122),
                   (0x2212, 0x2212), (0x25CC, 0x25CC)),
    "arabic": spans((0x20, 0x20), (0x60C, 0x60C), (0x61B, 0x61B), (0x61F, 0x61F), (0x621, 0x63A), (0x640, 0x655),
                    (0x660, 0x66C), (0x670, 0x671), (0x67E, 0x67E), (0x686, 0x686), (0x698, 0x698), (0x6A9, 0x6A9),
                    (0x6AF, 0x6AF), (0x6CC, 0x6CC), (0x6D4, 0x6D4), (0x6F0, 0x6F9), (0x200C, 0x200F), (0x25CC, 0x25CC)),
    "hebrew": spans((0x20, 0x20), (0x5B0, 0x5C7), (0x5D0, 0x5EA), (0x5EF, 0x5F4), (0x200C, 0x200F), (0x25CC, 0x25CC)),
    "japanese": japanese(),
}


def main():
    source, output = map(Path, sys.argv[1:])
    for name, (_, file, digest) in SOURCES.items():
        data = (source / file).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"{file} is a different version")
        font = TTFont(source / file, recalcTimestamp=False)
        place = {a.axisTag: {"wght": 500, "wdth": 100}[a.axisTag] for a in font["fvar"].axes}
        font = instantiateVariableFont(font, place)
        options = subset.Options()
        options.layout_features = FEATURES
        options.hinting = False
        options.notdef_outline = True
        options.glyph_names = False
        options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]
        options.drop_tables += ["STAT", "DSIG", "meta", "vhea", "vmtx", "VORG", "BASE"]
        worker = subset.Subsetter(options)
        worker.populate(unicodes=sorted(CHARACTERS[name]))
        worker.subset(font)
        font.recalcTimestamp = False
        font.save(output / f"{name}.ttf")


if __name__ == "__main__":
    main()
