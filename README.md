# Framewake

A game engine written in Blood for inspecting and replaying the decisions behind a frame.

Imagine a character falling through a moving platform. Rewind to the last good tick. Try a change to the collision rule on a separate timeline. Run the same inputs through both versions. Keep the shortest example that still reproduces the failure as a regression test.

## Current scope

Phase 1 establishes a headless simulation with integer movement, stable entity handles, bounded storage and fixed ticks. The first milestone is a run that agrees across different frame rates and worker counts.

## Direction

1. Capture checkpoints and inputs. Locate the first differing tick and field.
2. Render a small playable world. Integrate input, audio and physics.
3. Build scene editing, asset import and safe code replacement around the same simulation.
4. Expose editing and inspection to people and agents through shared operations.

These are goals. The engine is early, the API can change and there is no editor yet.

See [AGENTS.md](AGENTS.md) for the product principles and contributor guidance.
