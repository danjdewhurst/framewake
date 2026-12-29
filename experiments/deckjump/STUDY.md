# Portable jump studies

A study keeps the artwork and collision box with the recording. The
selected boundary and camera travel with the deck. In a timing trial,
the original comparison stays in the same file so the viewer can undo
the trial after reopening it. The [terminal example](README.md#keep-the-investigation)
uses the sample parcel.

## FJMP version 1

Use the extension `.fjmp`. All integers are unsigned little-endian
32-bit values unless the table says otherwise. Camera values use
little-endian IEEE 754 binary32. No padding separates fields or blocks.

| Offset | Field | Accepted values |
| --- | --- | --- |
| 0 | Magic | Four ASCII bytes `FJMP` |
| 4 | Format | 1 |
| 8 | Record count | 1 for solo, 2 for pair, 3 for timing |
| 12 | Selected boundary | 0 through the last boundary of either visible run |
| 16 | Undo boundary | 0 outside timing mode. In timing mode, any boundary of the saved pair |
| 20 | View flags | Bits 0 through 2 only |
| 24 | Yaw in radians | Finite float from −6.284 to 6.284 |
| 28 | Pitch in radians | Finite float from −1.571 to 1.571 |
| 32 | Zoom | Finite float from 0.25 to 4 |

Bit 2 switches the artwork to collision bodies. Bit 0 adds outlines to
artwork or selects the flat section of the bodies. Bit 1 frames the
whole route. The destination provides the aspect ratio. The file omits
wall time, playback state, live handles, file paths and GPU resources.

Each block starts with its length in bytes, excluding the length word.
The first block starts at offset 36. A final CRC-32 (as in zlib) covers
every preceding byte including the header and lengths.

| Mode | FWA1 blocks in order | GOBS blocks in order | Visible runs |
| --- | --- | --- | --- |
| Solo | Original | Original | Original |
| Pair | Original, revision | Original, revision | Original and revision |
| Timing | Original, revision | Original, revision, later | Revision and later |

An [FWA1 pack](../assets3d/README.md) contains up to 47,037 signed
32-bit little-endian words. The revision must retain the same body ID.
The later run uses the revision pack and moves the jump press from
input 0 to input 1. Each [GOBS block](../gantry/OBSERVATIONS.md#gobs-version-1)
contains the complete [GSCN recipe](../gantry/SCENE.md) and observations
from spawn to the last recorded boundary. The recipe retains all 180
inputs even after a fall.

## Validation and recovery

The reader caps the whole file at 2 MiB. This fits two maximum packs
and three histories with dense changes at all 181 boundaries. The
reader checks the header, checksum, block lengths, complete words and
end of file. It validates both deck layouts and replays the fixed jump,
the revision and the timing edit as applicable. Each GOBS block must
match the fresh export byte for byte. A matching final position alone
cannot establish that all intermediate observations match.

The selected boundary may be past the end of one visible run. The
other must have an observation there. The same rule applies separately
to the undo pair. If the original and revision both fall at 98 and the
later jump lands, the study can select 180 and undo to 98.

A mismatch anywhere rejects the entire study, including extraction.
Keep the source file intact. Use the build that wrote it to extract
historical GOBS files for [cross-build comparison](../gantry/OBSERVATIONS.md).
The checksum detects damage. It does not establish who made the file.
Artwork can change without changing a recording, so the file carries
each actual pack even if the two recipes match.
