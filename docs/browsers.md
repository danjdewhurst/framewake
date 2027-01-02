# Which browsers play the games

An exported game is one HTML file. It can reach a player in three ways, and a browser can support
one and not another:

- **Local file.** The player opens the HTML file from the device.
- **From a server.** The page comes from a server each time.
- **Offline after a visit.** The page came from a server once, and a service worker keeps it. The
  exported file has none. Add the [install kit](#let-players-install-a-game) for it.

The tables come from reports of the [browser check](#check-a-browser). “Works” needs a person for whom
each step worked on the device. Only touch or only the keyboard may be missing, if the device has no such
thing. “Script only” is a run without a person: nobody listened, and losing the
focus and leaving the page were simulated. “Not tried” means that nobody knows yet.

The WebKit build for Linux shares its engine with Safari, and it is not Safari. It says nothing about
an iPhone. No phone, Mac or Windows computer has a report so far.

<!-- The reports make this part: blood run browsers.main -->

| Browser | Local file | From a server | Offline after a visit |
| --- | --- | --- | --- |
| Chrome, Windows | Not tried | Not tried | Not tried |
| Edge, Windows | Not tried | Not tried | Not tried |
| Firefox, Windows | Not tried | Not tried | Not tried |
| Safari, macOS | Not tried | Not tried | Not tried |
| Chrome, macOS | Not tried | Not tried | Not tried |
| Firefox, macOS | Not tried | Not tried | Not tried |
| Chrome, Linux | 159.0.8154.112: Script only: 7 of 10, and 2 simulated | 159.0.8154.112: Script only: 7 of 10, and 2 simulated | 159.0.8154.112: Script only: 7 of 10, and 2 simulated |
| Firefox, Linux | 162.0: Script only: 6 of 10, and 2 simulated | 162.0: Script only: 6 of 10, and 2 simulated | 162.0: Script only: 6 of 10, and 2 simulated |
| WebKit, Linux (not Safari) | 27.2: Script only: 6 of 10, and 2 simulated | 27.2: Script only: 6 of 10, and 2 simulated | 27.2: Script only: 6 of 10, and 2 simulated |
| Safari, iPhone and iPad | Not tried | Not tried | Not tried |
| Chrome, Android | Not tried | Not tried | Not tried |
| Firefox, Android | Not tried | Not tried | Not tried |

### What each report says

| Report | Device | Ticks equal to native | Done | Simulated | In part | Fails | Not possible | Not tried |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [Chrome, Linux: Local file](../browsers/reports/chrome-linux-file.json) 159.0.8154.112, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, touch, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | – |
| [Chrome, Linux: From a server](../browsers/reports/chrome-linux-hosted.json) 159.0.8154.112, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, touch, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | – |
| [Chrome, Linux: Offline after a visit](../browsers/reports/chrome-linux-kept.json) 159.0.8154.112, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, touch, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | – |
| [Firefox, Linux: Local file](../browsers/reports/firefox-linux-file.json) 162.0, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | touch |
| [Firefox, Linux: From a server](../browsers/reports/firefox-linux-hosted.json) 162.0, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | touch |
| [Firefox, Linux: Offline after a visit](../browsers/reports/firefox-linux-kept.json) 162.0, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | touch |
| [WebKit, Linux (not Safari): Local file](../browsers/reports/webkit-linux-file.json) 27.2, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | touch |
| [WebKit, Linux (not Safari): From a server](../browsers/reports/webkit-linux-hosted.json) 27.2, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | touch |
| [WebKit, Linux (not Safari): Offline after a visit](../browsers/reports/webkit-linux-kept.json) 27.2, build `e0dcd2f5ef5b` | Ubuntu 26.04 on x86-64, without a screen, by a script | 342 | start, same ticks, keyboard, turning the screen, a recording to a file and back, saves | another window, leaving the page | sound | – | – | touch |

### What each browser offers

| | Chrome, Linux | Firefox, Linux | WebKit, Linux (not Safari) |
| --- | --- | --- | --- |
| Service worker | Yes | Yes | Yes |
| Ask for storage that stays | Yes | Yes | Yes |
| Full screen | Yes | Yes | Yes |
| Lock the orientation | Yes | Yes | No |
| Gamepad | Yes | Yes | Yes |
| Vibration | Yes | No | No |
| Keep the screen on | Yes | Yes | Yes |
| WebGL 2 | Yes | No | Yes |
| WebGPU | Yes | No | No |
| WebXR | Yes | No | No |

<!-- End of this part -->

The script had its server on the same computer, without HTTPS, which browsers trust like HTTPS. It had no
graphics card. A browser can leave out WebGL 2 and WebGPU for that reason.

## What the games do without a feature

| Without | What happens |
| --- | --- |
| WebAssembly | No game starts. |
| A tap or a key before sound | The browser keeps the sound off. The games start it from the sound button. |
| A sound device | The game goes on. If the browser reports an error, the game says that audio is unavailable. Firefox 162 on Linux gives no answer, so the sound button stays off without a message. |
| Local storage | The game goes on. [A save](../saves/web/README.md) gives `false`, and the page has to tell the player. |
| A safe address: HTTPS, a local file or a server on the same computer | The page of a [packaged project](../profiles/README.md) does not start, because it checks its files with Web Crypto. The install kit does not keep the game. An address such as `http://192.168.1.5` is not safe. |
| Service worker | The page needs its server each time. |
| Full screen | Crossing hides the button. |
| Gamepad | Keys and touch stay. |
| WebGL 2 | Most games draw without it. [Night market](../canvas2d/night/web/README.md) says that it cannot start. |

No game asks for vibration, for a screen that stays on, or for a fixed orientation.

Safari can delete what a page saved after seven days of use without a visit to that page. WebKit says
that an app on the Home Screen has its own count and that it does not intend to delete the data there
([WebKit, 2020](https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/)). Nobody tried
this here. Offer the player a way to save progress to a file.

## Let players install a game

Copy the kit and the exported game to one folder:

```sh
cp -r browsers/app my-site
cp target/crossing.html my-site/game.html
```

Change the two names in `my-site/app.webmanifest`, the title in `my-site/index.html` and `my-site/icon.png`.
Put the folder on a server with HTTPS. The server has to give `game.html` at that address, and not send the
browser to an address without `.html`. `game.html` has to be an exported page.

The first page says when the game is on the device. Then the player can add it to the Home Screen and
play without a network. A new `game.html` on the server arrives in the background. It opens at the start
after that. If the server sends an error, a login or a part of the page, the game on the device stays. The
other files of the kit stay until `sw.js` changes.

## Check a browser

Build the page once and use the same file on each device:

```sh
mkdir -p target
export BLOOD_WASM_LD="$(command -v wasm-ld)"
blood build studio --target wasm32-unknown-unknown --emit cdylib --release -o target/studio.wasm
blood run webexport.main -- check
```

1. For **Local file**, copy `target/check.html` to the device and open it in the browser.
2. For **From a server**, make a folder with the kit as above, with `target/check.html` as `game.html`. Open
   `game.html` at its HTTPS address.
3. For **Offline after a visit**, open the address of the folder. Wait until the page says that the game is on
   this device. Turn on airplane mode, close the browser and open `game.html` again. The top of the page has to
   say “kept on this device, without a network”.
4. Write the device and its system in the report. Do each step, and choose **Save report**.
5. Put the file in `browsers/reports` with a name such as `safari-ios-kept.json`. Run `blood run browsers.main`.

The names are `chrome`, `edge`, `firefox` and `safari`, then `windows`, `macos`, `linux`, `ios` or `android`, and then
`file`, `hosted` or `kept`. The tool refuses a report if the browser says that it is another one than its
name. Some browsers hide that, so use the one you name. Results do not stay after an update of the
browser. Read a report before you share it. It has the version of the browser, the size of the screen and what you wrote.

The check plays Crossing with the code of the exported game. At the start it plays a recording of 341 ticks,
and then the same buttons live. It compares each tick with the result of native Blood from the build.

### Run the script

The script goes through the steps in the Chrome, Firefox and WebKit of
[Playwright](https://playwright.dev/python/docs/browsers). It also opens the exported Crossing, and it compares
all ticks of Mote and Crossing from one exported page with the native player.

```sh
blood run webexport.main -- studio
blood build parcel.main --release -o target/parcel
target/parcel build profiles/project.json pocket target/pocket.html
target/parcel build profiles/project.json check target/check.tar
mkdir target/native
tar -xf target/check.tar -C target/native
(cd target/native && ./play --trace) > target/trace.jsonl
python3 -IB browsers/run.py target/reports
```

Firefox needs a sound device or a sound server for the sound step.
