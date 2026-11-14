import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import test from 'node:test'

const frontend = resolve(import.meta.dirname, '..')

// Every icon comes from the kit (`icons`, `Icon`, `navIcons`): CI's `npm run lint` runs the
// kit's Biome rule against icon packages, so a direct import fails the build (Misaka).
test('npm run lint rejects an icon package imported in a script or a component', () => {
  const dir = mkdtempSync(join(tmpdir(), 'thing-icon-imports-'))
  try {
    writeFileSync(
      join(dir, 'probe.ts'),
      "import { House } from 'lucide'\nexport const glyph = House\n",
    )
    writeFileSync(
      join(dir, 'Probe.vue'),
      '<template><AddOutline /></template>\n<script setup lang="ts">\nimport { AddOutline } from \'@vicons/ionicons5\'\n</script>\n',
    )
    const run = spawnSync('npm', ['run', 'lint', '--', dir], { cwd: frontend, encoding: 'utf8' })
    const output = run.stdout + run.stderr
    assert.notEqual(run.status, 0, output)
    const flagged = [...output.matchAll(/^(\S+):\d+:\d+ lint\/style\/noRestrictedImports/gm)].map(
      ([, file]) => file.split(/[\\/]/).pop(),
    )
    assert.deepEqual(flagged.sort(), ['Probe.vue', 'probe.ts'])
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})
