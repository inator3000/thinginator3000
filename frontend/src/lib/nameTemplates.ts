// A class's name template and the name it gives a Thing nobody named: the
// server's rules (backend app/contracts/name_templates.py, docs/reference/name-templates.md),
// so the form can show the name before it is saved and the class editor can
// check and preview a template.

export const DEFAULT_TEMPLATE = '{class} {maker} {model}'
export const TEMPLATE_MAX_LENGTH = 300
const NAME_MAX_LENGTH = 200

const CLASS_TOKEN = 'class'
/** The built-in tokens and the Thing's column each reads. */
const BUILTIN_TOKENS: Record<string, 'manufacturer' | 'model' | 'serial_number'> = {
  maker: 'manufacturer',
  manufacturer: 'manufacturer',
  model: 'model',
  serial: 'serial_number',
}
/** The field types a template may name (a slot is not a value). */
const NAMED_TYPES = new Set(['text', 'number', 'url', 'date', 'choice', 'boolean'])

const TOKEN = /\{([^{}]*)\}/g
const EMPTY_BRACKETS = /\(\s*\)|\[\s*\]/g
const EDGE = /^[\s,;:/|\-–—·]+|[\s,;:/|\-–—·]+$/g

export type TemplateField = { name: string; type: string; unit?: string | null }
export type TemplateColumns = Partial<
  Record<'manufacturer' | 'model' | 'serial_number', string | null>
>

/** How a token and a field name compare: any case, runs of spaces as one. The server
 * casefolds; this folds the same in every locale, `ß` and `ẞ` as `ss`, final `ς` as `σ`. */
export function tokenKey(text: string): string {
  return text.replace(/\s+/g, ' ').trim().toLowerCase().replace(/ß/g, 'ss').replace(/ς/g, 'σ')
}

/** The fields of a class a template may name. */
function namedFields<T extends TemplateField>(fields: readonly T[]): T[] {
  return fields.filter((field) => NAMED_TYPES.has(field.type))
}

/** The tokens of `template` that name nothing, as first written, each once. */
export function unknownTokens(template: string, fields: readonly TemplateField[]): string[] {
  const known = new Set([
    CLASS_TOKEN,
    ...Object.keys(BUILTIN_TOKENS),
    ...namedFields(fields).map((field) => tokenKey(field.name)),
  ])
  const seen = new Map<string, string>()
  for (const match of template.matchAll(TOKEN)) {
    const key = tokenKey(match[1])
    if (!known.has(key) && !seen.has(key)) seen.set(key, match[1])
  }
  return [...seen.values()]
}

/** `template` with the tokens of renamed fields (old name → new name) written with the new name. */
export function renameTokens(template: string, renamed: Record<string, string>): string {
  const keys = new Map(Object.entries(renamed).map(([old, next]) => [tokenKey(old), next]))
  return template.replace(TOKEN, (whole, token: string) => {
    const key = tokenKey(token)
    if (key === CLASS_TOKEN || key in BUILTIN_TOKENS || !keys.has(key)) return whole
    return `{${keys.get(key)}}`
  })
}

function tidy(text: string): string {
  let out = text.replace(/\s+/g, ' ')
  let previous = ''
  while (previous !== out) {
    previous = out
    out = out.replace(EMPTY_BRACKETS, '').replace(/\s+/g, ' ')
  }
  return out.replace(EDGE, '').trim()
}

const DECIMAL = /^(-?)(\d+)(?:[.,](\d+))?$/

/** A number as the server stores and shows it: `4.50` is `4.5`, `007` is `7`, `2,5` is `2.5`. */
function numberText(raw: string): string {
  const match = raw.trim().match(DECIMAL)
  if (!match) return raw.trim()
  const [, sign, whole, fraction = ''] = match
  const integer = whole.replace(/^0+(?=\d)/, '')
  const decimals = fraction.replace(/0+$/, '')
  const text = decimals ? `${integer}.${decimals}` : integer
  return text === '0' ? text : `${sign}${text}`
}

function fieldText(field: TemplateField, raw: string | null | undefined): string | null {
  if (raw == null || !raw.trim()) return null
  if (field.type === 'number') {
    const value = numberText(raw)
    return field.unit ? `${value} ${field.unit}` : value
  }
  if (field.type === 'boolean')
    return ['true', 'yes'].includes(raw.trim().toLowerCase()) ? field.name : null
  return raw
}

/**
 * The name `template` gives a Thing: `className` its first class's name (`null`: none),
 * `columns` its Details, `values` its values of the class's fields by field name.
 */
export function renderName(
  template: string | null | undefined,
  className: string | null,
  columns: TemplateColumns,
  fields: readonly TemplateField[],
  values: Readonly<Record<string, string | null | undefined>>,
): string {
  const source = template?.trim() ? template : DEFAULT_TEMPLATE
  const byKey = new Map<string, [TemplateField, string | null | undefined]>()
  for (const field of namedFields(fields)) {
    const key = tokenKey(field.name)
    if (!byKey.has(key)) byKey.set(key, [field, values[field.name]])
  }
  let namedAny = false
  let filledAny = false
  const rendered = source.replace(TOKEN, (_whole, token: string) => {
    const key = tokenKey(token)
    if (key === CLASS_TOKEN) return className ?? ''
    namedAny = true
    let text: string | null | undefined = null
    if (key in BUILTIN_TOKENS) text = columns[BUILTIN_TOKENS[key]]
    else if (byKey.has(key)) {
      const [field, raw] = byKey.get(key)!
      text = fieldText(field, raw)
    }
    const clean = (text ?? '').replace(/\s+/g, ' ').trim()
    if (clean) filledAny = true
    return clean
  })
  let name = tidy(rendered)
  if ((namedAny && !filledAny) || !name)
    name = className ? `Untitled ${className}` : 'Untitled thing'
  return name.slice(0, NAME_MAX_LENGTH).trimEnd()
}

/**
 * The template after the class editor's fields changed: a field's tokens follow it to its
 * new name, as the server does on save. `named` is the name each field's tokens carry now
 * (by field key), updated here; no two fields' tokens carry the same name.
 *
 * A field whose name changed follows unless its new name is empty, a built-in token,
 * another field's name as typed, or the name another field's tokens carry and keep. Its
 * tokens wait under the last name they had and follow once that name is free. The fields
 * that follow move together, so names passed between them (a swap, a round) keep each
 * field's tokens; typing through another field's name never takes them.
 */
export function followRenames(
  template: string,
  named: Map<string, string>,
  fields: readonly { key: string; name: string }[],
): string {
  const wanted = new Map<string, string>()
  for (const field of fields) {
    const name = field.name.trim()
    const key = tokenKey(name)
    if (!name || name === named.get(field.key)) continue
    if (key === CLASS_TOKEN || key in BUILTIN_TOKENS) continue
    if (fields.some((other) => other.key !== field.key && tokenKey(other.name) === key)) continue
    wanted.set(field.key, name)
  }
  // A field can follow only to a name no field that stays put carries.
  for (let dropped = true; dropped; ) {
    dropped = false
    for (const [self, name] of wanted) {
      const key = tokenKey(name)
      const held = fields.some(
        (other) =>
          other.key !== self &&
          !wanted.has(other.key) &&
          tokenKey(named.get(other.key) ?? '') === key,
      )
      if (held) {
        wanted.delete(self)
        dropped = true
      }
    }
  }
  const renamed: Record<string, string> = {}
  for (const [self, name] of wanted) {
    const old = named.get(self)
    if (old !== undefined) renamed[old] = name
    named.set(self, name)
  }
  return Object.keys(renamed).length ? renameTokens(template, renamed) : template
}

/** What the class editor suggests after a `{`: the tokens a template of these fields may use. */
export function tokenSuggestions(fields: readonly TemplateField[]): string[] {
  const names = namedFields(fields)
    .map((field) => field.name.trim())
    .filter(Boolean)
  return [...new Set(['class', 'maker', 'model', 'serial', ...names])]
}
