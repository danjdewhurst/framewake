# Framewake website

The site uses the latest stable GitHub release. Its tag supplies the Markdown,
images and source links. GitHub supplies the release notes and asset list.
The site runs without client JavaScript.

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

For offline use, fetch packages and tags once and save the release metadata
outside the repository while online.

```sh
gh api repos/danjdewhurst/framewake/releases/latest > ~/framewake-release.json
```

With that cache, tag and snapshot available, rebuild offline with

```sh
BLOOD_OFFLINE=1 blood build sitegen.main --dev --frozen -o ./build/sitegen
./build/sitegen ~/framewake-release.json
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
It tests pull requests that
change the site and publishes on site changes to main or GitHub release events.
Run it manually after changing which release is latest or publishing with
GitHub Actions' built-in token, which can suppress release events.
If the build or link check fails, the previous deployment stays live.

Attach all assets to a draft before publishing. Release builds retry for up
to 225 seconds of backoff. If an upload takes longer, rerun the workflow
after it finishes. Unpublishing a release rebuilds from the previous stable tag.
