# Text in many languages

Turn fonts and UTF-8 text into pixels. This Blood package shapes Arabic,
mixes writing directions, wraps lines, falls back between fonts and picks
plural forms. It needs no system library, display or network connection. It
draws into the same RGBA8 buffers as [draw](../draw/view.blood). For a fixed
5 × 7 label, [draw.View.label](../docs/labels.md) is enough.

![Settings in Arabic at 150% text size with high contrast](../docs/menus-arabic.png)

## Draw a paragraph

Add `typeset`, `draw` and `framewake` to your dependencies. Read your own
TrueType files and pass their bytes in.

```blood
fn greeting(latin: [u8], arabic: [u8], view: draw.View, mut pixels: [u32]) -> bool {
    // The first font that has a character draws it.
    let first = typeset.Font.open(latin) ?? return false
    let second = typeset.Font.open(arabic) ?? return false
    let fonts = typeset.Fonts.new([move first, move second]) ?? return false
    let text = "Mote says مرحبا to everyone."
    let p = fonts.layout(text, typeset.Style { size: 20, width: 240 }) ?? return false
    if p.missing != 0 || p.unsupported != 0 { return false }
    fonts.paint(view, mut pixels, framewake.Vec2 { x: 16, y: 16 }, p, draw.rgba(255, 255, 255, 255))
}
```

Use fonts that you ship with your game. A damaged file gives wrong shapes
within fixed memory limits, but it can be slow to lay out.

Keep `Fonts` and the `Paragraph` between frames. Lay out again only when the
text or its style changes. A repeated paint then allocates nothing.
`Paragraph.caret` and `Paragraph.offset_at` place a caret and turn a click
into a byte offset.

`Paragraph` reports what went wrong:

- `missing` counts characters that no font has. They show an empty box.
- `unsupported` counts letters from scripts that need other shaping rules.
- `split` counts lines that ended inside a word. The word was wider than the
  line, or than the room after the spaces that the text starts with.

## Translate messages

Keep one JSON file for each language. [The demo's files](../menus/demo/text)
are a complete set.

```json
{
  "framewake_messages": 1,
  "locale": "pl",
  "name": "Polski",
  "text": {"held": "Mote podnosi {item}."},
  "counts": {"candle": {"one": "{n} świeca", "few": "{n} świece", "many": "{n} świec", "other": "{n} świecy"}}
}
```

`Messages.decode` refuses unknown fields, unknown plural forms and unfinished
placeholders. Put the source language first in `Catalogue.new`.

- `choose` takes the player's preferred languages and returns the best match.
- `say` fills `{name}` placeholders. Each value keeps its own direction, so a
  Latin name cannot reorder an Arabic sentence.
- `count` picks the plural form for a whole number. There are no rules for
  fractions or ordinals.
- `gaps` lists every missing, extra or mismatched message. Call it in a test.
  A plural form must use `{n}` unless it stands for a single number.
  A missing message falls back to the source language, then to its key.
- `characters` lists everything that the messages show. Check it against your
  fonts before a release.

## What it covers

| Area | Support |
| --- | --- |
| Scripts | Latin, Greek, Cyrillic, Armenian, Hebrew, Arabic, Han, kana and precomposed Hangul. Arabic joins and both right-to-left scripts place marks. |
| Direction | The Unicode 16 bidirectional algorithm, with isolates, embeddings and mirrored brackets. |
| Line breaks | The Unicode 16 line breaking algorithm. An overlong word breaks between letters. |
| Fonts | TrueType files with `glyf` outlines, up to 16 MiB and eight at a time. Variable fonts open at their default weight. |
| OpenType | Single, multiple, ligature and contextual substitution. Single, pair, mark and contextual positioning. |
| Plurals | 73 language tags. |

These need another tool or more work:

- Indic scripts, Thai, Khmer, Myanmar, Tibetan and other scripts that reorder
  letters. `unsupported` counts their letters.
- Thai, Lao, Khmer and Burmese line breaks, which need a dictionary.
- CFF fonts, font collections, colour emoji, hinting, hyphenation and vertical text.

## Fonts in this folder

[fonts](fonts) holds small subsets of Noto Sans, Noto Sans Arabic, Noto Sans
Hebrew and Noto Sans JP under the [SIL Open Font License](fonts/OFL.txt). Keep
that file with them. The Japanese subset has kana and the characters that the
demo uses, not a full set. [subset.py](fonts/subset.py) rebuilds them from
pinned sources. It needs fontTools. Games and tests do not.

The character tables come from the Unicode Character Database 16.0. Keep the
[Unicode licence](UNICODE-LICENSE.txt) with them.

## Check it

```sh
export BLOOD_OFFLINE=1
blood test --engine native typeset
mkdir -p target
blood build typeproof.main --release -o target/typeproof
printf 'Zoë lit 3 lamps. أضاءت 3 مصابيح.' > target/words.txt
target/typeproof image 24 220 target/words.txt target/words.png typeset/fonts/latin.ttf typeset/fonts/arabic.ttf
```

To repeat the conformance tests, download the
[Unicode 16.0 database](https://www.unicode.org/Public/16.0.0/ucd/) files that
[the generator](tables/main.blood) names into one folder.

```sh
blood build typetables.main --release -o target/typetables
target/typetables verify UCD_FOLDER
```

Every case passes: 91,707 in `BidiCharacterTest.txt` and 16,672 in
`LineBreakTest.txt`.
