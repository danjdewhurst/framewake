import { requiredAssets, uploadedAssets } from './assets.mjs'
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { test } from 'node:test'
import assert from 'node:assert/strict'

const files = readdirSync('dist', { recursive: true })
const pages = files.filter((path) => path.endsWith('.html'))
test('all local pages, images and section links resolve', () => {
  assert.ok(pages.includes('docs/index.html'))
  const broken = new Set()
  const captures = new Set()
  for (const page of pages) {
    const html = readFileSync('dist/' + page, 'utf8')
    for (const [, link] of html.matchAll(/(?:href|src)="([/#][^"]*)"/g)) {
      const { pathname, hash } = new URL(link, 'https://local/' + page)
      if (pathname.startsWith('/experiments/') && pathname.endsWith('.png')) captures.add(pathname.slice(1))
      const target = 'dist' + pathname + (pathname.endsWith('/') ? 'index.html' : '')
      if (
        !existsSync(target) ||
        (hash && !readFileSync(target, 'utf8').includes(`id="${hash.slice(1)}"`))
      )
        broken.add(link)
    }
  }
  assert.deepEqual([...broken], [])
  const emitted = files.filter((path) => path.startsWith('experiments/') && statSync('dist/' + path).isFile())
  assert.deepEqual(new Set(emitted), captures, 'Only linked experiment PNGs belong in the site')
})

test('guide downloads match the assets on the release page', () => {
  const release = readFileSync('dist/releases/index.html', 'utf8')
  const assets = new Set([...release.matchAll(/<li><a href="([^"]+)">/g)].map((match) => match[1]))
  assert.ok([...assets].some((url) => url.endsWith('/framewake.html')))
  for (const page of pages) {
    const html = readFileSync('dist/' + page, 'utf8')
    for (const [, url] of html.matchAll(
      /href="(https:\/\/github\.com\/danjdewhurst\/framewake\/releases\/download\/[^"?#]+)/g,
    ))
      assert.ok(assets.has(url), page + ' links to ' + url)
  }
})

test('publication waits for the checksum file', () => {
  const files = requiredAssets.filter((name) => name !== 'SHA256SUMS')
    .map((name) => ({ name, state: 'uploaded' }))
  assert.throws(() => uploadedAssets(files), /SHA256SUMS/)
  files.push({ name: 'SHA256SUMS', state: 'starter' })
  assert.throws(() => uploadedAssets(files), /SHA256SUMS/)
  files.at(-1).state = 'uploaded'
  assert.ok(uploadedAssets(files).has('SHA256SUMS'))
})

function pngSize(path) {
  const data = readFileSync('dist' + path)
  return data.readUInt32BE(16) + 'x' + data.readUInt32BE(20)
}

test('share cards use the public page URL and a large image', () => {
  const origin = 'https://framewake.ddewhurst.com'
  assert.equal(pngSize('/social.png'), '1200x630')
  for (const page of pages) {
    const html = readFileSync('dist/' + page, 'utf8')
    if (page === '404.html') {
      assert.match(html, /name="robots" content="noindex"/)
      continue
    }
    const url = origin + '/' + page.replace(/index\.html$/, '')
    assert.ok(html.includes(`rel="canonical" href="${url}"`), page)
    assert.ok(html.includes(`property="og:url" content="${url}"`), page)
    for (const key of ['og:image', 'twitter:image'])
      assert.ok(html.includes(`"${key}" content="${origin}/social.png"`), page)
  }
})

test('manifest and touch icons have the advertised dimensions', () => {
  const manifest = JSON.parse(readFileSync('dist/site.webmanifest', 'utf8'))
  assert.equal(manifest.start_url, '/')
  assert.ok(manifest.icons.some((icon) => icon.purpose === 'maskable'))
  for (const icon of manifest.icons) assert.equal(pngSize(icon.src), icon.sizes)
  assert.equal(pngSize('/apple-touch-icon.png'), '180x180')
  assert.equal(pngSize('/favicon-32.png'), '32x32')
})
