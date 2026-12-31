# Framewake website

The site uses the latest stable GitHub release for guides, images, source
links and eight 2D games and demos. Blood Rush is a separate experimental
3D preview. Its tag is pinned in [play_assets.blood](src/play_assets.blood).

## Play in the browser

Open `/play/` and choose a game. Each page loads a sandboxed copy of the
released HTML. Help explains the controls and links to the source,
licence or notices and offline download. Fill window keeps the same
game running. Choose Exit above the game to return. Press P first if
Blood Rush has locked the mouse. In Blood Rush, download the sample from
Help and select **Open run** on the title screen. Choose **Compare runs**
to jump to the first change in input, state, score or health. To try a
weaker shot, choose **Test a rule**, then **Run test**. Use **Save trial**
to download the source and trial together. **Discard** keeps your game
and the original recording.
Use F11 to enter or leave fullscreen in desktop Chrome. Crossing also
has a fullscreen button.

Only the listed games can run scripts. The gallery, surrounding pages
and guides stay script-free. The builder checks each game, the
preview notices and the sample recording against GitHub’s SHA-256
digests and the release’s verified `SHA256SUMS`. It checks the staged
game bytes again before publication. File digests in URLs keep old and
new versions separate. To update Blood Rush, review the new preview, change
`PREVIEW` and run the checks below.

For tags with a dedicated [documentation index](../docs/README.md), that
file supplies `/docs/`. The root README introduces the project on GitHub.
Older releases keep using their root README for the documentation page.

## Build locally

Use Blood 0.0.25, Clang, Git, `chmod` and an authenticated GitHub CLI. Run these
commands from `site/`, which has its own Blood workspace and lockfile.

```sh
git fetch origin --tags
blood pkg fetch
blood check --frozen
blood lint --frozen
blood test --frozen sitegen
blood build sitegen.main --dev --frozen -o ./build/sitegen
./build/sitegen
```

The builder reads the latest stable release from GitHub. It takes guide text
and images from the matching local Git tag. It uses Redweft's
[`StaticSite`](https://github.com/danjdewhurst/redweft/blob/main/docs/static-sites.md)
to write a staging directory. It checks links, downloads, social cards and
icons before replacing `dist/`. Serve that directory at the root of a static host.
The Inter font and its licence are in `public/`.

A pull request that changes a guide or image also builds its own guides as
the next release. This catches a broken page before the tag exists.

To save the inputs for offline builds, fetch the locked packages and
tags first. Give the builder a new private directory. Keep this cache
outside the repository. It contains trusted release metadata and the
downloaded files from both tags.

```sh
./build/sitegen --cache "$HOME/framewake-inputs"
```

Repeat the build without GitHub access. Older caches with only the
stable metadata need the download step above once.

```sh
BLOOD_OFFLINE=1 blood build sitegen.main --dev --frozen -o ./build/sitegen
./build/sitegen "$HOME/framewake-inputs/latest.json"
```

## Check play locally

The optional browser test needs Python 3, Playwright and Chrome. It
uses the built site in `dist/` with the network disabled. No server is
needed. It opens all nine games at desktop and phone sizes, checks
navigation, exercises each game on desktop and retries Blood Rush
with touch input. It reads the sample link from the local build, opens
the recording in the sandboxed player, compares health at the same
boundary and checks that saving preserves every byte. On a test host
without WebGL 2 hardware, add `--swiftshader` to use software rendering.

```sh
python3 -EB play_test.py
```

## Publish

Use a Cloudflare Pages Direct Upload project named `framewake` with production
branch `main`. Set the GitHub Actions variable `CLOUDFLARE_ACCOUNT_ID` and
secret `CLOUDFLARE_API_TOKEN`. The token needs Cloudflare Pages Edit on the
target account. Keep DNS credentials out of GitHub.

After the first deployment, associate `framewake.ddewhurst.com` with the
project in Pages before pointing the CNAME at the project's pages.dev hostname.

The site workflow uses the generator from main. Its Blood publisher uses
`curl` to upload the validated directory and check deployment status.
Run it from `site/` so it can attach [the Pages rules](_headers) to the
deployment. HTML responses request `no-transform` to prevent Cloudflare
from rewriting licence email addresses or adding scripts. This can also
disable compression for HTML. The rules leave other assets alone.

The workflow tests pull requests that change the site. It publishes on
site changes to main or GitHub release events.
Run it manually after changing which release is latest or publishing with
GitHub Actions' built-in token, which can suppress release events.
If the build or link check fails, the previous deployment stays live.

Attach all assets to a draft before publishing. Release builds retry for up
to 225 seconds of backoff. If an upload takes longer, rerun the workflow
after it finishes. Unpublishing a release rebuilds from the previous stable tag.
