# Build your first game

## Quick start

Use [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25) with Clang. The current tests run on Linux x86-64. The original flight also ran on macOS on Apple Silicon with Xcode Command Line Tools.

```sh
git clone https://github.com/danjdewhurst/framewake.git
cd framewake
blood run flight.main --release
```

The [flight example](../example/main.blood) runs the same two-second route six times. The pilot starts at the origin, moves right by two units per tick, then turns at tick 45 and moves up by three units per tick.

```text
30 Hz | 120 ticks | serial and parallel reached (90, 225)
60 Hz | 120 ticks | serial and parallel reached (90, 225)
144 Hz | 120 ticks | serial and parallel reached (90, 225)
```

Try changing the turn to tick 60. The pilot should finish at `(120, 180)`. The example exits with an error until you update the expected position too.

### Start your own game

Download the [Linux package](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/framewake-linux-x86_64.tar.gz), extract it and run `./framewake new ../my-game` from the extracted folder. Choose an unused name under an existing directory.

To build the [project generator](../scaffold/README.md) from source, install Blood 0.0.25 and Clang. Run these commands from the repository root.

```sh
BLOOD_OFFLINE=1 blood run scaffoldbuild.main --release -- target/framewake
target/framewake new ../my-game
cd ../my-game
blood run headless.main --release
blood test --engine native
```

The executable creates projects offline without Python or Blood. Each project includes tests, a guide and the local engine packages. The default project also includes Firefly. Building the game needs Blood 0.0.25 and Clang.

To start without a sample game, build the generator from this checkout
and run `target/framewake new ../my-depot --template blank` from the
repository root. [Build Latch](../scaffold/latch/README.md) in a blank
project, trace a parcel through a closed gate and keep the fix as a test.

### Open your own game in Studio

Use a generator and Studio built from this checkout. They must come from
the same source. Install LLVM's `wasm-ld` too. Run these from the
repository root.

```sh
export BLOOD_OFFLINE=1
export BLOOD_WASM_LD="$(command -v wasm-ld)"
mkdir -p target
blood build studio --target wasm32-unknown-unknown --emit cdylib --release -o target/studio.wasm
blood run webexport.main -- studio
target/framewake new ../my-sled --template studio
cd ../my-sled
mkdir target
blood build projects --target wasm32-unknown-unknown --emit cdylib --release -o target/sled.wasm
```

1. Open `target/framewake.html` from the checkout in a browser.
2. Choose **Game projects**, then **Open**. Select `target/sled.wasm`
   from your project. **Sled** opens next to Mote and Crossing.
3. Set **Glide** to 20 and choose **Apply changes**. The same pushes now
   carry the sled past the shelter and over the edge.
4. Choose **Save trial**. Keep the file as a test with the project's own
   `wake suite`, or **Discard** the trial to return to the original run.

![After, Sled from a generated project paused at its first failed assertion](studio-module-sled.png)

The [project guide](../scaffold/sled/README.md) is also the `README.md` of
your project. It saves a failure, runs the suite, exports a Linux player
and one HTML file, then shows how to replace Sled with your own rules.
You never edit Framewake's source.

Try the experimental **Skyhook** 3D game from the extracted Linux package. The first command runs without a compiler. The others create and run an editable Blood project.

```sh
./skyhook --shift-lift 261 5 266
./framewake new ../my-lift --template skyhook
cd ../my-lift
blood run skyhookcli.main --release
blood run skyhookcli.main --release -- --shift-lift 261 5 266
```

Move a lift five centimetres. The rider leaves one tick later and docks with the same jump press. The [Skyhook guide](../scaffold/skyhook.md) shows how to change the level in Blood. The game runs in the terminal without a display.

Run `./framewake assets --help` from the extracted Linux package to [edit game assets offline](../scaffold/README.md#edit-game-assets-offline). The same tool can extract and replace Windpost and Tidewatch sprites and sounds, or convert a static GLB from the experimental Blender profile.

[Download Mote](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/mote.html) and open it offline to try a small playable project. To make your own copy, run these commands from the extracted Linux package. From a source checkout use `target/framewake` in place of `./framewake`.

```sh
./framewake new ../my-pond --template minimal
cd ../my-pond
blood run demo.main --release
```

In **Mote**, steer a spirit over a pond to light three lanterns. The demo lights the last one at tick 124. It restores tick 120 and checks the result after four more inputs. [Move one lantern](../minimal/README.md#move-the-last-lantern) to see the same route fall short. On Linux x86-64 with SDL2, run `blood run moteplay.main --release` and steer with WASD or the arrow keys.

![The spirit approaches the last lantern above a moonlit pond](mote.png)

You can [share your pond as one offline page](../minimal/README.md#share-a-browser-game). Hold a lantern to steer towards it. See Mote on a [desktop](mote-web.png), a [phone in portrait](mote-touch.png) or a [phone in landscape](mote-wide.png).

**Firefly** is the default. Edit `game/game.blood` to change the course. On Linux with SDL2 run `blood run play.main --release` to fly it.

For a platformer with editable terrain and a replay workshop, start a **Windpost** project. Run these commands from the extracted Linux package. From a source checkout use `target/framewake` in place of `./framewake`.

```sh
./framewake new ../my-platformer --template windpost
cd ../my-platformer
blood run post.main --release
```

Edit `windpost/game/islands.blood` to change the terrain. Run `blood run postplay.main --release` on Linux with SDL2 to play the result.

To share an offline browser game, add LLVM's `wasm-ld`. Follow the [Firefly](../starter/README.md#share-a-browser-game), [Mote](../minimal/README.md#share-a-browser-game) or [Windpost](../scaffold/windpost.md#build-the-offline-browser-workshop) guide in the project. Share the generated HTML file on its own.

[All guides](README.md) · [Play the offline examples](play.md) · [Record and edit a Crossing run](crossing-tour.md) · [Use the engine from Blood](engine-guide.md)
