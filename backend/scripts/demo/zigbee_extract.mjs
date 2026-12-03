// Extracts the device list the demo's seed is built from (README "Demo
// instance"): vendor, model, description and what each device exposes, from
// zigbee-herdsman-converters (MIT, Koen Kanters and contributors).
// Data only: no documentation text or pictures (zigbee2mqtt.io's are GPL-3.0).
//
// Run it again only to move to another converters version, then commit the
// output; the seed reads the committed file and never needs npm:
//
//   mkdir /tmp/zhc && cd /tmp/zhc && echo '{"private":true}' > package.json
//   npm install --ignore-scripts zigbee-herdsman-converters@26.139.0
//   node backend/scripts/demo/zigbee_extract.mjs /tmp/zhc/node_modules/zigbee-herdsman-converters \
//     > /tmp/zhc-devices.json
//   python -I backend/scripts/demo/build_seed.py /tmp/zhc-devices.json backend/scripts/demo/seed.json
import { readdirSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { join, resolve } from 'node:path'

const root = resolve(process.argv[2] ?? '')
const require = createRequire(join(root, 'package.json'))
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))
const zhc = require(root)

// Each exposed value as a short record: its kind and name, a unit, and the
// features a light, switch, lock or climate groups.
function expose(one) {
  const out = { type: one.type }
  const name = one.property ?? one.name
  if (name) out.name = name
  if (one.unit) out.unit = one.unit
  if (Array.isArray(one.values)) out.values = one.values.slice(0, 12).map(String)
  if (typeof one.value_min === 'number') out.min = one.value_min
  if (typeof one.value_max === 'number') out.max = one.value_max
  if (Array.isArray(one.features) && one.features.length) {
    out.features = one.features.map((feature) => feature.property ?? feature.name).filter(Boolean)
  }
  return out
}

const devices = []
const files = readdirSync(join(root, 'dist', 'devices'))
  .filter((file) => file.endsWith('.js'))
  .sort()
for (const file of files) {
  let definitions
  try {
    definitions = require(join(root, 'dist', 'devices', file)).definitions
  } catch {
    continue
  }
  if (!Array.isArray(definitions)) continue
  for (const raw of definitions) {
    let exposes = []
    try {
      const definition = zhc.prepareDefinition(raw)
      const list =
        typeof definition.exposes === 'function'
          ? definition.exposes(undefined, {})
          : definition.exposes
      exposes = (list ?? []).map(expose)
    } catch {
      exposes = []
    }
    if (!raw.vendor || !raw.model || !raw.description) continue
    devices.push({
      vendor: String(raw.vendor),
      model: String(raw.model),
      description: String(raw.description),
      exposes,
    })
  }
}
devices.sort((a, b) =>
  (a.vendor + '\u0000' + a.model).localeCompare(b.vendor + '\u0000' + b.model, 'en'),
)

process.stdout.write(
  `${JSON.stringify({
    source: 'zigbee-herdsman-converters',
    version: pkg.version,
    license: 'MIT',
    copyright: 'Copyright (c) 2018 Koen Kanters',
    url: 'https://github.com/Koenkk/zigbee-herdsman-converters',
    devices,
  })}\n`,
)
