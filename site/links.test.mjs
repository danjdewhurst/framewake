import { requiredAssets, uploadedAssets } from './assets.mjs'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { test } from 'node:test'
import assert from 'node:assert/strict'

const pages = readdirSync('dist', { recursive: true }).filter((path) => path.endsWith('.html'))
test('all local pages, images and section links resolve', () => {
  assert.ok(pages.includes('docs/index.html'))
  const broken = new Set()
  for (const page of pages) {
    const html = readFileSync('dist/' + page, 'utf8')
    for (const [, link] of html.matchAll(/(?:href|src)="([/#][^"]*)"/g)) {
      const { pathname, hash } = new URL(link, 'https://local/' + page)
      const target = 'dist' + pathname + (pathname.endsWith('/') ? 'index.html' : '')
      if (
        !existsSync(target) ||
        (hash && !readFileSync(target, 'utf8').includes(`id="${hash.slice(1)}"`))
      )
        broken.add(link)
    }
  }
  assert.deepEqual([...broken], [])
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
