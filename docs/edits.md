# Edit a Crossing recording

Build `wake` with Blood 0.0.25. Run these commands in the workspace root with fresh output paths. Redirecting to an input path would erase that file before `wake` starts.

```sh
mkdir -p target
blood build wake.main --release -o target/wake
target/wake demo > harbour.json
echo '{"version":1,"edits":[[7,3,0],[8,340,7]]}' > trial.patch.json
target/wake edit harbour.json trial.patch.json > trial.json
target/wake inspect trial.json
```

This patch sets grace to zero and changes the last recorded button mask. The courier falls after 39 ticks. The document still has 341 inputs, including the 302 unused ones. To undo, discard `trial.json` and use `harbour.json` again.

## Patch version 1

Use a regular UTF-8 JSON file up to 65,536 bytes, including whitespace. Supply exactly two fields, `version` equal to 1 and `edits` containing zero to 256 arrays of nonnegative i32 integers. Each array starts with an opcode. Use zero-based indices into the result of the preceding commands.

| Array | Effect |
| --- | --- |
| `[1,index,x,y,width,height]` | Replace a pier. Translate supported endpoints as described below. |
| `[2,x,y,width,height]` | Append a pier. |
| `[3,index]` | Remove a pier. Later indices shift down by one. Leave both endpoints in place. |
| `[4,x,y,width,height]` | Set the spawn position and character size. |
| `[5,x,y]` | Set the beacon foot. |
| `[6,y]` | Set the fall threshold. |
| `[7,ruleIndex,value]` | Set speed (0), gravity (1), jump speed (2), grace (3) or buffer (4). |
| `[8,tick,mask]` | Replace one raw input. Append if the tick equals the input count. Gaps are invalid. |
| `[9,count]` | Keep the first `count` inputs. The count cannot increase. |

Measure support immediately before replacing a pier. The spawn bottom must touch the pier top and overlap it horizontally by at least one pixel. The beacon must lie on the top, including the left edge and excluding the right edge. Move each supported endpoint by the change in the pier's top-left position. Resizing alone leaves the endpoints in place.

Use masks 0 through 7. Add 1 for left, 2 for right and 4 for a jump press. All inputs survive a change to the scene or rules, even if playback stops early. See [Recordings](recordings.md) for the scene format and limits.

## Atomic application

`Document.edited(patch)` applies commands in order to a copy. Each command must respect numeric bounds and the limits of 128 piers and 36,000 inputs. Support and clearance may be missing until the end of the batch. For example, `{"version":1,"edits":[[3,0],[2,0,200,132,22]]}` replaces the harbour's first pier with an identical one at the end of the list.

The final document must pass the same validation as `Document.encode()`. A valid scene can still have an unreachable beacon. Success returns a new document. Any invalid command or final scene returns `None`. The original remains available in both cases.

`wake edit SCENE PATCH` reads a regular scene file up to 262,144 bytes. It writes the new document to stdout on success. Invalid arguments, files or edits give status 1 and no document. An output failure gives status 2. Diagnostics go to stderr. Use the output only after status 0.
