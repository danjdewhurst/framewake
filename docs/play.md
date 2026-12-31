# Play the offline examples

## Try Framewake Studio

[Download Framewake Studio](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/framewake.html) and open the file in a browser. It works offline. The harbour project starts with a failed jump and a successful retry. Both use the same buttons.

1. Turn on **Ghost** to see the two actors together. Choose **Left platform** to see the first unsupported pose.
2. Choose **Position Y differs**. Switch between **Original** and **Trial** at boundary 30. The trial has started moving up.
3. In **Trial**, set **Jump grace** to 0. Both attempts now fall. Undo to restore the successful jump.
4. Choose **Jump pressed**, then **Take control**. The game waits at boundary 29. Press Space to jump, then hold Right to cross the gap. **Discard** returns to the recording. **Keep trial** replaces only the trial.

Choose **Jump pressed** and switch between runs. The inspector shows why the same press at tick 29 fails in **Original** and works in **Trial**. It also shows the position after that tick.

Choose **Grace differs** to go back to boundary 28. The trial has three ticks of grace left. Both actors are still in the same place. **Compare runs** finds differences at 12 of the 40 shared boundaries. The last difference is at 39. Only the trial reaches the next 302 boundaries.

![The trial clears the first gap while the original falls](studio.png)

[Studio guide](../studio/EDITOR.md) · [Build from source](../studio/README.md#build) · [Edit a recording from the command line](edits.md)

## Compare a flight in Mote

Download [Mote](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/mote.html) and [a recording from a different build](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/far-lantern.mote). Open the HTML file offline. Steer the spirit with the arrow keys or hold a lantern on the pond.

1. Choose **Runs** to pause. Choose **Open .mote** and select `far-lantern.mote`.
2. The log jumps to boundary 124. Both spirits are at (272, 48). The original lit two lanterns. The replay lit all three. Expand **Rule settings**. The last lantern moved from (284, 48) to (280, 48). Close the settings.
3. Choose **Step details**. The recorded input moved the spirit right from (270, 48) to (272, 48). The replay checked the lantern at (280, 48). Its squared distance of 64 met the limit of 64.
4. Choose **Show views** and step forward once. The original continues to 126. The replay ended at 124, so the last two boundaries have no partner.
5. Return to **First change** and step back once to boundary 123. Choose **Take control → Resume**. Steer left to miss the lantern, then fly back to light it.
6. Choose **Trial** to save either flight. **Discard trial** returns to your live flight. **Keep trial** replaces it. Open **Runs** again to see the recording you imported.

In the flight log, both views draw the current pond. The log compares position and lit lanterns at every shared boundary. [Record a flight in your own build](../minimal/README.md#keep-a-run-across-builds) to test a change with the same controls.

![Mote shows two lanterns lit in the original and three in the replay at boundary 124](mote-flight-log.png)

**Try moving the lantern.** With the sample open, choose **Rule settings → Use recorded → Preview move**. A uses the current pond. B puts only lantern 3 back at (284, 48). Choose **Step through**. At boundary 124, A is eight pixels from the light and B is twelve pixels away. A lights the lantern at the limit. B needs both remaining steps to win. **Save move** downloads B. **Back** leaves your original flight in place.

[Try the same move from the command line](../minimal/README.md#try-a-lantern-move) · [See the side-by-side trial](mote-lantern.png)

**Recording compatibility.** New flights include the speed, edge inset, squared lighting distance and lantern centres. They use MOTR v2 and need a player from 0.30.0 or later. Older recordings still open and show **Not recorded** for the settings. **Save original** keeps their exact bytes.

[Check the settings](../minimal/README.md#check-the-settings) · [See a moved lantern](mote-rules.png) · [Flight log guide](../minimal/README.md#compare-flights-in-the-browser) · [Phone layout](mote-compare.png) · [Start your own game](getting-started.md#start-your-own-game)

[Trial controls](mote-trial.png) · [Retry on Linux](../minimal/README.md#retry-from-a-saved-boundary) · [Take control of a replay](../minimal/README.md#take-control-of-a-replay)

To test one input in Mote, open **Step details** at 124. Choose **Up** under **Try instead**, then choose **Preview**. A replays the saved controls in this build. B changes input 123 and keeps the two remaining controls. **Save edit** downloads B. **Back** returns to the original step.

[Change one input](../minimal/README.md#change-one-input) · [Step details on a phone](mote-step.png) · [Preview the edit](mote-edit.png) · [Explain a step from the command line](../minimal/README.md#explain-one-step)

To compare two saved flights, open `far-lantern.mote`, choose **Save replay**, then choose **Compare file** and select the replay you saved. Choose **Step through**. At boundary 124 the spirit is at (272, 48) in both flights. The third lantern is lit only in the replay. Choose **Split & rejoin**. The positions match at 124, but the lights differ through this last shared boundary. Only the original continues to 126. During a trial, **Trial → Compare** compares the new route with the original.

[Find where two paths meet again](../minimal/README.md#find-where-two-paths-meet-again) · [See a rejoin](mote-rejoin.png)

[Compare saved flights](mote-pair.png) · [Step through two flights](mote-stored.png) · [Compare a trial](mote-trial-diff.png) · [Read the report in a terminal](../minimal/README.md#compare-two-recordings)

## Repair a route in Windpost

[Download Windpost](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/windpost.html) and open the workshop offline. The courier falls before the first jump. Paint grass in the marked cell. The same buttons now deliver the letter and collect all six stamps.

Choose **First difference** to see the courier lose support at boundary 47. At boundary 58 the cyan ghost of the original is falling. The trial is still rising. Undo the tile and choose **Inputs → Move jump to 49** to repair the recording instead.

![Windpost compares the original jump with the same jump on a longer ledge](windpost-web.png)

[Workshop guide](../windpost/web/README.md) · [Touch layout](windpost-touch.png) · [Linux player](../windpost/player/README.md) · [Command-line tools](../windpost/README.md)

Choose [Open → Art & sound](../windpost/web/README.md#preview-art-and-sound). Preview **Dusk** or try your own courier sheet and effects. Choose **Apply to both** to keep the same jump with the new look and sound. **Save → Offline workshop** keeps both routes and the new assets together. Windpost and Tidewatch share the [Blood asset package](assets.md). Each game defines its own sprite layout and sound bank.

Start from the original demo and choose **Rules → Set grace to 5**. [Inspect tick 51](../windpost/web/README.md#inspect-a-jump) to see why the same press now works. **Save → Route** keeps the map, movement rules and full recording together. [Replay the file](../windpost/route.md) with the command-line tool or the Linux player.

## Retry a flight in Firefly

[Download Firefly](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/firefly.html) and open it offline. Choose **Play** and fly straight until you hit a thorn. Choose **Rewind**, drag to tick 90 and choose **Fly**. Hold **Up** for about a third of a second. The cyan ghost shows your first flight. Pause and choose **Swap** to return to it.

Run `./firefly` in the [Linux package](../release/linux.md#firefly) or `blood run headless.main --release` from source. The example compares both routes and identifies the first different actor field at boundary 91.

![The browser retry flies above the cyan ghost of the original at boundary 120](firefly-web.png)

**Save** downloads the active flight, including the remaining recorded inputs. Swap and save again to keep both. You can open a Linux flight in the browser or compare browser flights with the command-line program.

Before you start a new flight in the browser, open [**Events**](../starter/README.md#inspect-a-flight-in-the-browser). Choose **Any event** and turn on **Auto-pause**. Close the panel and choose **Play**. Fly straight to pause on the first pickup at boundary 55. Resume to see why the firefly lost at 144. It stayed level while thorn 4 moved two pixels left.

![Firefly shows the contact with thorn 4 and the resulting loss at boundary 144](firefly-events.png)

On Linux with SDL2, run `blood run play.main --release`. Fly straight until you hit the first thorn. Press **H** to show collision boxes, then **Left** to step back one tick. **Right** repeats the collision. Press **Z** to rewind a second and **P** to resume. Steer with **Up** and **Down**. Press **X** to swap flights after a change.

In the [Linux package](../release/linux.md#firefly), run `./firefly-player --break any`. Fly straight to pause on the pickup at boundary 55. Press **P** to continue to the loss at 144. Use **[** and **]** to move between those events. The terminal shows the inputs, motion, contacts and outcome at each stop.

![The firefly just touches the thorn before the fatal step](firefly-boxes.png)

[Play, record and edit Firefly](../starter/README.md) · [Touch controls](firefly-touch.png) · [Events on a phone](firefly-events-mobile.png) · [Game rules](../starter/game/game.blood) · [Replay and compare](../starter/headless/main.blood)

### Try a Blood rule on the same flight

Download [Firefly](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/firefly.html) and [the saved rule comparison](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/firefly-assist.json). Open the HTML file offline. Choose **Open** and select `firefly-assist.json`. You can inspect both runs without a compiler or a change to either of your flight slots.

Both runs use the same 144 inputs. The [new rule](../starter/assist.blood.example) starts at tick 137. At boundary 138 the trial rises two pixels. Press **]** to visit the next change. Choose **End 144** to see the original hit thorn 4. The trial is still flying when the recording stops.

![The same input at tick 137 keeps the original level and lifts the trial by two pixels](firefly-comparison.png)

To reproduce the comparison from source, use Blood 0.0.25 and Clang. Only use projects and rules you trust. Both temporary builds run with your permissions. Choose an unused name for the result.

On Linux, run this from the Framewake checkout.

```sh
mkdir -p target
blood run starter/retry.blood -- --save target/trial.json starter/assist.blood.example
```

On macOS, use Python 3.9 or later for the launcher. You can also run this on Linux as an independent check. Use a different output name if you kept the first result.

```sh
mkdir -p target
python3 starter/retry.py --save target/trial.json starter/assist.blood.example &&
    python3 starter/retry.py --show target/trial.json
```

Open `target/trial.json` in Firefly to [compare both runs](../starter/README.md#compare-a-rule-in-the-browser). The viewer checks each step against its copy of the game. It cannot verify which source file produced the trial. [Try your own rule or recording](../starter/RETRY.md).

## Play Tidewatch

[Download Tidewatch](https://github.com/danjdewhurst/framewake/releases/download/v0.42.0/tidewatch.html) and open it offline. Steer the white boat through five districts. Collect three lanterns and reach the green lighthouse. The patrols move on every second turn.

![The first district of Tidewatch](tidewatch.png)

Press ↑ twice to collect the first lantern. Press Z to undo the second move, then Space to wait instead. Open **Logbook** and choose **Swap voyages** to get back to the original route. Press Y to redo the pickup.

To [inspect a capture](../tidewatch/README.md#inspect-a-turn), start a new voyage in Gull Haven and wait 18 times. Choose **Inspect last turn**. Patrol 0 moved onto your cell. Choose **Retry from turn 17** and move east. You escape that patrol step. Open **Logbook → Swap voyages** to recover the original.

![Salt Lock shows which gates opened before the patrol moved](tidewatch-turn.png)

To [explain one order](tidewatch-events.md), run `./logbook explain voyage.json 1` on your saved route in the [Linux package](../release/linux.md#tidewatch). Turn 1 is the second order. The report shows whether you collected the lantern and which cells the patrol occupied before and after the move.

To [change the art and sound](../tidewatch/README.md#change-the-art-and-sound), open **Logbook → Art & sound**. Try a sprite sheet or a short WAV effect at the current turn. Save the assets or export a new offline game. Save each voyage separately to keep the recorded orders.

[Play and build guide](../tidewatch/README.md) · [Play and record on Linux](../tidewatch-player/README.md) · [Compare voyages or edit asset packs from the command line](../logbook/README.md)

[All guides](README.md) · [Build your first game](getting-started.md) · [Record and edit a Crossing run](crossing-tour.md) · [Use the engine from Blood](engine-guide.md)
