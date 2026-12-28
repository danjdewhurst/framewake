# Framewake website

The site uses the latest stable GitHub release. Its tag supplies the Markdown,
images and source links. GitHub supplies the release notes and asset list.
The site runs without client JavaScript.

## Build locally

Use Node.js 24, npm, Git and an authenticated GitHub CLI. From this directory run

```sh
git fetch origin --tags
npm ci
npm run build
npm test
```

The output is in `dist/`. Serve it at the root of a static host.
For an offline rebuild, save the response from
`gh api repos/danjdewhurst/framewake/releases/latest` and run
`npm run build -- /path/to/release.json` with that tag available locally.

## Publish

Use a Cloudflare Pages Direct Upload project named `framewake` with production
branch `main`. Set the GitHub Actions variable `CLOUDFLARE_ACCOUNT_ID` and
secret `CLOUDFLARE_API_TOKEN`. The token needs Cloudflare Pages Edit on the
target account. Keep DNS credentials out of GitHub.

After the first deployment, associate `framewake.ddewhurst.com` with the
project in Pages before pointing the CNAME at the project's pages.dev hostname.

The site workflow uses the generator from main. It tests pull requests that
change the site and publishes on site changes to main or GitHub release events.
Run it manually after changing which release is latest or publishing with
GitHub Actions' built-in token, which can suppress release events.
If the build or link check fails, the previous deployment stays live.

Attach all assets to a draft before publishing. Release builds retry for up
to 225 seconds of backoff. If an upload takes longer, rerun the workflow
after it finishes. Unpublishing a release rebuilds from the previous stable tag.
