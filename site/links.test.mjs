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
