import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import test from 'node:test'
import { build } from 'vite'
import { NOTICES_FILE, thirdPartyNotices } from '../thirdPartyNotices.ts'

const pkg = (name, extra = {}) =>
  JSON.stringify({
    name,
    version: '1.2.3',
    license: 'MIT',
    type: 'module',
    main: 'index.js',
    ...extra,
  })

/** Builds an app of `files` with the plugin; the notices it wrote. */
async function notices(files) {
  const root = mkdtempSync(join(tmpdir(), 'thing-notices-'))
  try {
    for (const [name, text] of Object.entries({
      'package.json': pkg('app'),
      'index.html': '<script type="module" src="/main.js"></script>',
      ...files,
    })) {
      mkdirSync(dirname(join(root, name)), { recursive: true })
      writeFileSync(join(root, name), text)
    }
    await build({
      root,
      configFile: false,
      logLevel: 'silent',
      build: { assetsInlineLimit: 0 },
      plugins: [thirdPartyNotices()],
    })
    return readFileSync(join(root, 'dist', NOTICES_FILE), 'utf8')
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
}

test('the built app carries the licence texts of what it bundles, and of nothing else', async () => {
  const text = await notices({
    'main.js':
      "import { used } from 'used'\nimport { unused } from 'unused'\nimport './app.css'\nused()\n",
    'app.css': "@import 'styles/theme.css';\n@import 'fonts/face.css';\n",
    'node_modules/used/package.json': pkg('used'),
    'node_modules/used/index.js': "export const used = () => console.log('used')\n",
    'node_modules/used/LICENSE': 'Copyright Used Authors',
    'node_modules/used/icons/LICENSE-icons.txt': 'Copyright Icon Authors',
    'node_modules/unused/package.json': pkg('unused', { sideEffects: false }),
    'node_modules/unused/index.js': "export const unused = () => console.log('unused')\n",
    'node_modules/unused/LICENSE': 'Copyright Unused Authors',
    'node_modules/styles/package.json': pkg('styles', { license: 'ISC' }),
    'node_modules/styles/theme.css': ':root { --a: 1px }\n',
    'node_modules/styles/license.md': 'Copyright Style Authors',
    'node_modules/fonts/package.json': pkg('fonts', { license: 'OFL-1.1' }),
    'node_modules/fonts/face.css': '@font-face { font-family: F; src: url(./f.woff2) }\n',
    'node_modules/fonts/f.woff2': 'font',
    'node_modules/fonts/LICENSE': 'Copyright Font Authors',
    'node_modules/never/package.json': pkg('never'),
  })
  for (const part of [
    'used 1.2.3 (MIT)',
    'Copyright Used Authors',
    'Copyright Icon Authors',
    'styles 1.2.3 (ISC)',
    'Copyright Style Authors',
    'fonts 1.2.3 (OFL-1.1)',
    'Copyright Font Authors',
  ]) {
    assert.ok(text.includes(part), `${part} is missing from:\n${text}`)
  }
  assert.doesNotMatch(text, /unused|Unused|never/)
})

test('a bundled package without a licence text stops the build', async () => {
  await assert.rejects(
    notices({
      'main.js': "import 'bare'\n",
      'node_modules/bare/package.json': pkg('bare'),
      'node_modules/bare/index.js': "console.log('bare')\n",
    }),
    /bare 1\.2\.3 is bundled and ships no licence text/,
  )
})
