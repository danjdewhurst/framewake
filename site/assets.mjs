// GitHub may announce publication before release/build.py's files are all available.
export const requiredAssets = [
  'framewake.html',
  'crossing.html',
  'tidewatch.html',
  'firefly.html',
  'windpost.html',
  'framewake-linux-x86_64.tar.gz',
  'SHA256SUMS',
]

export function uploadedAssets(assets) {
  const ready = new Set(assets.filter((asset) => asset.state === 'uploaded').map((asset) => asset.name))
  for (const name of requiredAssets) {
    if (!ready.has(name)) throw Error('Release upload incomplete: ' + name)
  }
  return ready
}
