import { uploadedAssets } from './assets.mjs'
import { execFileSync } from 'node:child_process'
import { copyFileSync, cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import MarkdownIt from 'markdown-it'
import GithubSlugger from 'github-slugger'

const repo = 'https://github.com/danjdewhurst/framewake'
const release = JSON.parse(
  process.argv[2]
    ? readFileSync(process.argv[2], 'utf8')
    : execFileSync('gh', ['api', 'repos/danjdewhurst/framewake/releases/latest']),
)
const tag = release.tag_name
if (!/^v\d+\.\d+\.\d+$/.test(tag) || release.draft || release.prerelease)
  throw Error('Expected a stable Framewake release')
const downloads = uploadedAssets(release.assets)
const download = (name) => repo + '/releases/download/' + tag + '/' + encodeURIComponent(name)
const source = (name) => repo + '/blob/' + tag + '/' + name
const git = (...args) => execFileSync('git', ['-C', '..', ...args], { maxBuffer: 25e6 })
const ref = 'refs/tags/' + tag
const files = git('ls-tree', '-r', '--name-only', ref).toString().trim().split('\n')
const docs = files.filter(
  (file) => file.endsWith('.md') && !file.endsWith('AGENTS.md') && !file.startsWith('site/'),
)
const route = (file) =>
  '/docs/' +
  file
    .replace(/README\.md$/, '')
    .replace(/\.md$/, '/')
    .replace(/^docs\//, '')
const read = (file) => git('show', ref + ':' + file)
const md = new MarkdownIt()
const escape = md.utils.escapeHtml
const images = new Set(files.filter((name) => /^docs\/.*\.(png|svg)$/.test(name)))

// Keep guides and images local. Source links must open the same version on GitHub.
function render(markdown, file = 'README.md') {
  const slugger = new GithubSlugger()
  const tokens = md.parse(markdown, {})
  for (const [i, token] of tokens.entries()) {
    if (token.type === 'heading_open')
      token.attrSet('id', slugger.slug(tokens[i + 1].content.replace(/[`*]/g, '')))
    for (const child of token.children ?? []) {
      const attr = child.type === 'image' ? 'src' : 'href'
      const href = child.attrGet(attr)
      if (!href) continue
      if (href.startsWith(repo + '/releases/download/')) {
        const url = new URL(href)
        const name = decodeURIComponent(url.pathname.split('/').at(-1))
        if (!downloads.has(name)) throw Error('Missing download ' + href)
        child.attrSet(attr, download(name) + url.search + url.hash)
        continue
      }
      const local = href.startsWith(source('')) ? '/' + href.slice(source('').length) : href
      if (/^(?:[a-z]+:|#|\/\/)/i.test(local)) continue
      const { pathname, hash } = new URL(local, 'https://local/' + file)
      const path = pathname.slice(1)
      // Experiment guides keep their captures beside the source. Include
      // only referenced PNGs from this tag, for both links and inline images.
      if (path.startsWith('experiments/') && path.endsWith('.png') && files.includes(path)) images.add(path)
      const url = docs.includes(path) ? route(path) : /\.(png|svg)$/.test(path) ? pathname : source(path)
      child.attrSet(attr, url + hash)
    }
  }
  return md.renderer.render(tokens, md.options, {})
}

rmSync('dist', { recursive: true, force: true })
cpSync('public', 'dist', { recursive: true })
function write(path, data) {
  const target = join('dist', path)
  mkdirSync(dirname(target), { recursive: true })
  writeFileSync(target, data)
}
for (const file of ['style.css', 'wake.svg', 'cube.svg']) copyFileSync(file, 'dist/' + file)
const font = 'node_modules/@fontsource-variable/inter/'
copyFileSync(font + 'files/inter-latin-wght-normal.woff2', 'dist/inter.woff2')
copyFileSync(font + 'LICENSE', 'dist/inter-license.txt')

const origin = 'https://framewake.ddewhurst.com'
const imageAlt = 'Framewake, a 2D game engine in Blood. A coral cube leaves a wireframe trail.'

function page(path, title, main) {
  const label = path === '/' ? 'Framewake · ' + title : title + ' · Framewake'
  const description = path === '/'
    ? 'A 2D game engine in Blood. Replay a jump, change the rules and compare both runs.'
    : path === '/releases/'
      ? 'Download Framewake ' + tag + ' and read the release notes.'
      : title + ' — Framewake ' + tag + ' documentation and examples.'
  const metadata = path === '/404.html' ? '<meta name="robots" content="noindex">' : `
<link rel="canonical" href="${escape(origin + path)}">
<meta name="description" content="${escape(description)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Framewake">
<meta property="og:title" content="${escape(label)}">
<meta property="og:description" content="${escape(description)}">
<meta property="og:url" content="${escape(origin + path)}">
<meta property="og:image" content="${origin}/social.png">
<meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="${imageAlt}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${escape(label)}">
<meta name="twitter:description" content="${escape(description)}">
<meta name="twitter:image" content="${origin}/social.png">
<meta name="twitter:image:alt" content="${imageAlt}">`
  write(
    path === '/404.html' ? path : path + 'index.html',
    `<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escape(label)}</title>
${metadata}
<meta name="theme-color" content="#0e1220">
<link rel="manifest" href="/site.webmanifest">
<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="/cube.svg" sizes="any" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png" sizes="180x180">
<link rel="stylesheet" href="/style.css">
</head><body>
<header><a class="brand" href="/"><img src="/cube.svg" alt="">Framewake</a>
<nav><a href="/docs/">Documentation</a><a href="/#examples">Examples</a>
<a href="/releases/">Releases</a><a href="${repo}">GitHub ↗</a></nav></header>
<main>${main}</main>
<footer><a href="${source('LICENSE')}">MIT licence</a><a href="${repo}">GitHub ↗</a></footer>
</body></html>`,
  )
}

page(
  '/404.html',
  'Page not found',
  `<article class="release"><h1>Page not found</h1>
<p><a href="/docs/">Browse the documentation for ${tag}</a></p></article>`,
)

const examples = [
  ['Windpost', 'windpost-web', 'repair-a-route-in-windpost'],
  ['Firefly', 'firefly-web', 'retry-a-flight-in-firefly'],
  ['Tidewatch', 'tidewatch', 'play-tidewatch'],
]
page(
  '/',
  '2D game engine in Blood',
  `
<section class="hero"><h1>Framewake</h1>
<p>A 2D game engine in Blood. Replay a jump, change the rules and compare both runs.</p>
<div class="buttons"><a href="/docs/#quick-start">Get started →</a>
<a href="${download('framewake.html')}">↓ Studio ${tag}</a></div></section>
<section id="examples"><h2>Examples</h2><div class="games">
${examples.map(([name, image, id]) => `<a href="/docs/#${id}"><span><img src="/docs/${image}.png" alt=""></span>${name} ↗</a>`).join('\n')}
</div></section>`,
)

for (const file of docs) {
  const text = read(file).toString()
  const title = text.match(/^# (.+)$/m)?.[1] ?? 'Documentation'
  const body =
    file === 'README.md'
      ? '# Documentation\n\n' + text.replace(/^!\[.*?\]\(docs\/framewake\.svg\)\s*/, '')
      : text
  page(
    route(file),
    title,
    `<div class="guide">
  <aside><strong>Framewake ${tag}</strong>
  <a href="/docs/">Overview</a><a href="/docs/#quick-start">Quick start</a>
  <a href="/docs/studio/EDITOR/">Studio guide</a><a href="/docs/#engine-guide">Engine guide</a>
  <a href="/docs/#tests-and-benchmarks">Tests and benchmarks</a>
  <a href="${source(file)}">View source ↗</a></aside>
  <article>${render(body, file)}</article></div>`,
  )
}
page(
  '/releases/',
  'Releases',
  `<article class="release"><h1>Releases</h1>
<h2>${escape(release.name || tag)}</h2>
<p><a href="${repo}/releases">All releases on GitHub ↗</a></p>
<ul>${[...downloads].map((name) => `<li><a href="${download(name)}">${escape(name)}</a></li>`).join('')}</ul>
${render(release.body || '')}</article>`,
)
for (const file of images) write(file, read(file))
console.log(`Built ${docs.length} guides for ${tag}`)
