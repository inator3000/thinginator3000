// Writes kit_is_emoji.json: the ui-kit's own isEmoji answer for a sample of
// one-emoji candidates, which the server's card icon rule is held to.
// Run from frontend/ after a kit bump:
//   node ../backend/tests/fixtures/kit_is_emoji.mjs
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const kit = resolve('node_modules/@inator3000/ui-kit')
const { version } = JSON.parse(readFileSync(`${kit}/package.json`, 'utf8'))
const { isEmoji } = await import(pathToFileURL(`${kit}/dist/v2.js`).href)

// Each base with what may follow it in a pasted emoji.
const suffixes = [
  '',
  '️',
  '︎',
  '\u{1F3FB}',
  '‍',
  '‍\u{1F525}',
  '⃣',
  '️⃣',
  '́',
  '\u{1F525}',
  'a',
  '‍♂️',
  '\u{E0067}\u{E007F}',
  '\u{1F1FA}',
  '\u{1F3FB}️',
]
const bases = []
for (let code = 0xa0; code <= 0x33ff; code += 97) bases.push(code)
for (let code = 0x1f000; code <= 0x1faff; code += 23) bases.push(code)
for (const char of '0123456789#*؀') bases.push(char.codePointAt(0))
const named = [
  '🔧',
  '🇺🇦',
  '👨‍👩‍👧',
  '1️⃣',
  '1⃣',
  '#️⃣',
  '❤️',
  '👍🏽',
  '🏴󠁧󠁢󠁳󠁣󠁴󠁿',
  '🏳️‍🌈',
  '❤️‍🔥',
  '🚲',
  '🍳',
  '⌚',
  '⌚︎',
  '©️',
  '©',
  '™',
  '↔',
  '‼',
  'ℹ',
  '〰',
  '🇺',
  '🇺🇦🇺',
  '©‍',
  '↔‍',
  '©‍™',
  '™‍↔',
  'a⃣',
  '©⃣',
  '🔧‍🔧',
  '©‍🔥',
  '©🏽',
  '👍🏻️',
  '❤️‍',
  '🔧‍',
  '⌚́',
  '★️',
  '\u{1F7F1}️',
  '🇺🇦‍🔥',
  '1️⃣‍🔥',
  '🔧🔧',
  '🔧x',
  '1',
  '#',
]
const texts = new Set(named)
for (const base of bases)
  for (const suffix of suffixes) texts.add(String.fromCodePoint(base) + suffix)
const cases = [...texts].map((text) => [text, isEmoji(text)])
writeFileSync(
  new URL('kit_is_emoji.json', import.meta.url),
  `${JSON.stringify({ kit: version, cases })}\n`,
)
console.log(
  `${cases.length} cases from ui-kit ${version}, ${cases.filter(([, yes]) => yes).length} emoji`,
)
