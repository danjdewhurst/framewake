# Studio replay evidence

[Build and compare two versions](../README.md#check-replay-after-changing-the-simulation).
The tool replays each saved track from spawn, even when the project
was saved while paused in the middle of a jump. It records the native
result at capture time. It cannot recover observations from a browser
session that predated the capture.

## Read the result

- Exit 0 means a complete capture or a full match on comparison.
- Exit 1 means a validated comparison found a difference. Each changed
  track reports the first differing boundary, incoming input, field and
  signed values. At boundary zero there is no input. Ties follow the word
  order below.
- Exit 2 means no reliable comparison is available. Examples include
  file errors, an unknown format, a bad checksum, missing or extra rows,
  different trial controls and a new build that ends a run before its
  saved controls run out. A capture needs an unused file name. Discard
  any incomplete output after a failed write.

A changed source fingerprint alone does not imply changed simulation.
The fingerprint identifies the staged Blood sources and manifests.
It excludes tests, the generated fingerprint, compiler binaries and host
environment. Keep the build and compiler details with performance reports.

## SOBS version 1

All integers are little-endian. The first 16 bytes are the ASCII magic
`SOBS`, version 1, row width 72 and embedded project length in bytes.
The next 64 bytes are a lowercase hexadecimal SHA-256 fingerprint of
the sorted source checksum manifest. Then come the exact FWE1 project,
all original rows in ascending boundary order and all trial rows if present.
The last four bytes are a CRC-32 of everything before them. This checks
accidental corruption. It cannot establish provenance. Treat the evidence
as private whenever the project or its imported assets are private.

The embedded project declares each input count. A track has exactly one
more row than inputs. Each row contains the 72 signed 32-bit words exposed
by Relay's native observer.

| Words | Value |
| --- | --- |
| 0–1 | Boundary and last recorded boundary |
| 2–5 | Outcome, relay count, floor contact and jump decision |
| 6–9 | Last departure, last press, grace setting and incoming input mask |
| 10–15 | Actor lower and upper XYZ |
| 16–21 | Actor velocity and fractional carry XYZ |
| 22–23 | Remaining grace and jump buffer |
| 24–71 | Lower and upper XYZ for each of the eight boxes in ID order |

Version 1 accepts status codes 0–3, relay counts 0–2, floor IDs 0–5
and jump codes 0–2. Departure and press are −1 or an earlier input index.
Only the last row may have a terminal status. A trial shorter than the
original must have one. These checks apply even after a difference.
They cannot prove the original build produced every recorded value.

The limit is 18,000 inputs per track, 520,424 project bytes and
10,889,084 evidence bytes. An active track can run out of recorded
input. The tool makes no claims about the missing future, graphics,
platform handles or internal fields outside this table.

## Test the tool

Run `bash experiments/studio3d/build.sh --check-evidence` from the repository
root with Python 3. The independent checks compile a temporary second
build that changes the launch speed for five grace ticks. The trial first
moves one extra grid unit on boundary 2. The original matches. Tests cover
both directions, a temporary difference at spawn, malformed and partial
captures, overwrite refusal, empty input and two full-length tracks.
The full Studio check also compares these rows to the offline browser.
