import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join, relative, sep } from 'node:path'
import type { Plugin } from 'vite'

export const NOTICES_FILE = 'third-party-licenses.txt'

const MODULES = `${sep}node_modules${sep}`
const LICENSE_FILE = /^(licen[cs]e|copying|copyright|notice|third[-_ ]party)/i

/** The directory of the npm package a bundled file comes from. */
function packageDir(file: string): string | undefined {
  const at = file.lastIndexOf(MODULES)
  if (at < 0) return undefined
  let dir = dirname(file)
  // A package may hold a nameless package.json deeper (`dist/esm`): the one
  // with a version is its own.
  while (dir.length > at + MODULES.length) {
    const manifest = join(dir, 'package.json')
    if (existsSync(manifest) && JSON.parse(readFileSync(manifest, 'utf8')).version) return dir
    dir = dirname(dir)
  }
  return undefined
}

/** Every licence and notice file a package ships, those of works inside it (a
 * font, an icon set) included. */
function licenseFiles(dir: string): string[] {
  return readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile() && LICENSE_FILE.test(entry.name))
    .map((entry) => join(entry.parentPath, entry.name))
    .filter((file) => !relative(dir, file).split(sep).includes('node_modules'))
    .sort()
}

/** Writes `third-party-licenses.txt` beside the built app: the name, version
 * and licence texts of every npm package with code, styles or fonts in the
 * bundle, read from the packages themselves as the bundle is made. A package
 * that ships no licence text stops the build. */
export function thirdPartyNotices(): Plugin {
  return {
    name: 'third-party-notices',
    apply: 'build',
    generateBundle(_, bundle) {
      const { root } = this.environment.config
      const files = new Set<string>()
      for (const output of Object.values(bundle)) {
        if (output.type === 'asset') {
          for (const name of output.originalFileNames) files.add(join(root, name))
          continue
        }
        for (const [id, module] of Object.entries(output.modules)) {
          if (module.renderedLength > 0) files.add(id)
        }
      }
      // A stylesheet is taken out of its chunk before this; the packages one of
      // the app's own imports by name (Tailwind) never become modules.
      for (const id of this.getModuleIds()) {
        const file = id.split('?')[0]!
        if (!file.endsWith('.css')) continue
        files.add(file)
        if (file.includes(MODULES) || !existsSync(file)) continue
        for (const [, path] of readFileSync(file, 'utf8').matchAll(
          /@import\s+['"]([^'"./][^'"]*)/g,
        )) {
          files.add(join(root, 'node_modules', path!))
        }
      }

      const packages = new Set<string>()
      for (const file of files) {
        const dir = packageDir(file.split('?')[0]!)
        if (dir) packages.add(dir)
      }
      const sections = [...packages].map((dir) => {
        const { name, version, license } = JSON.parse(
          readFileSync(join(dir, 'package.json'), 'utf8'),
        )
        const texts = licenseFiles(dir)
        if (!texts.length) this.error(`${name} ${version} is bundled and ships no licence text`)
        return {
          title: `${name} ${version} (${license})`,
          text: texts
            .map((file) => `--- ${relative(dir, file)}\n\n${readFileSync(file, 'utf8').trim()}`)
            .join('\n\n'),
        }
      })
      sections.sort((a, b) => (a.title < b.title ? -1 : 1))
      this.emitFile({
        type: 'asset',
        fileName: NOTICES_FILE,
        source: [
          'Third-party software in this web app, with the licence texts each package ships.',
          ...sections.map(({ title, text }) => `${'='.repeat(78)}\n${title}\n\n${text}`),
        ]
          .join('\n\n')
          .concat('\n'),
      })
    },
  }
}
