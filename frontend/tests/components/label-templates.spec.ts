// A label template as the editor reads it: its YAML read and checked as the
// server checks it, the first problem named by its line; the Thing's fields
// put into its text; and the template a print starts with for a label size
// or a sheet stock.
import { parseData, locateKey, lineAt, stringifyData } from '@inator3000/ui-kit/data-format'
import { describe, expect, it } from 'vitest'
import { builtinTemplate } from '../../src/lib/niimbot/builtins'
import {
  applyLabelTemplates,
  dropLabelTemplate,
  keepLabelTemplate,
  startingSheetTemplate,
  startingTemplate,
  templateChoices,
} from '../../src/lib/niimbot/templateStore'
import { pastThePrinter, readTemplateText } from '../../src/lib/niimbot/templateText'
import {
  checkTemplate,
  fieldProblem,
  fillFields,
  inWrittenOrder,
  namedFields,
  starterTemplate,
  templateDefinition,
} from '../../src/lib/niimbot/templates'

const codec = { parseData, locateKey, lineAt, stringifyData } as never

const EXAMPLE = `name: Shelf label
size: 12x40
items:
  - qrcode: {x: 0, y: 0, size: 12}
  - text: "{name}"
    x: 13
    y: 1
    font: 9
    lines: 2
  - text: "{code} · {place}"
    x: 13
    y: 8
    font: 7
`

describe('a template’s YAML', () => {
  it('reads the example as a 12 × 40 mm template of a code and two texts', () => {
    const read = readTemplateText(EXAMPLE, codec)
    expect(read.state).toBe('ok')
    if (read.state !== 'ok') return
    expect(read.spec.name).toBe('Shelf label')
    expect(read.spec.size).toEqual({ across: 12, along: 40 })
    expect(read.spec.items.map((one) => one.kind)).toEqual(['qrcode', 'text', 'text'])
    expect(read.spec.items[1]).toMatchObject({ font: 9, lines: 2, align: 'left', width: null })
  })

  it('starts a new template, written one key a line, as the same template the example is', () => {
    // The example is the starter as it was, its QR code's place in a {…} mapping.
    const starter = starterTemplate({ across: 12, along: 40 })
    expect(starter).not.toMatch(/[{]\s*\w+:/)
    const read = readTemplateText(starter, codec)
    const example = readTemplateText(EXAMPLE, codec)
    if (read.state !== 'ok' || example.state !== 'ok') throw new Error(JSON.stringify(read))
    expect(templateDefinition(read.spec)).toEqual(templateDefinition(example.spec))
    expect(templateDefinition(read.spec).items[0]).toEqual({ qrcode: { x: 0, y: 0, size: 12 } })
    // Saved and opened again, the QR code reads as the starter wrote it.
    const qr = '  - qrcode:\n      x: 0\n      y: 0\n      size: 12\n'
    expect(starter).toContain(qr)
    expect(stringifyData(inWrittenOrder(templateDefinition(read.spec)), 'yaml')).toContain(qr)
  })

  it('names the line of a position outside the label', () => {
    const read = readTemplateText(EXAMPLE.replace('x: 13\n    y: 8', 'x: 41\n    y: 8'), codec)
    expect(read).toEqual({
      state: 'error',
      line: 11,
      problem: 'x 41 mm is outside a 40 mm label',
      more: 0,
    })
  })

  it('names the line of an unknown field, of an item of no kind, and counts the rest', () => {
    const bad = EXAMPLE.replace('"{code} · {place}"', '"{code} · {shelf}"').replace(
      '  - qrcode:',
      '  - barcode:',
    )
    const read = readTemplateText(bad, codec)
    expect(read).toMatchObject({ state: 'error', line: 4, more: 1 })
    if (read.state === 'error')
      expect(read.problem).toBe('an item is one of qrcode, text, line, rect')
  })

  it('says where the YAML itself stops reading', () => {
    const read = readTemplateText('name: Shelf\nsize: 12x40\nitems:\n  - text: "{name}\n', codec)
    expect(read.state).toBe('error')
    if (read.state === 'error') expect(read.line).toBeGreaterThanOrEqual(4)
    expect(readTemplateText('', codec)).toEqual({ state: 'empty' })
  })

  it('names a missing key at its item', () => {
    const read = readTemplateText(EXAMPLE.replace('    x: 13\n    y: 1\n', '    x: 13\n'), codec)
    expect(read).toMatchObject({ state: 'error', line: 5 })
    if (read.state === 'error') expect(read.problem).toMatch(/^y is missing: a text takes x, y/)
  })

  it('warns of what reaches past the 12 mm a D11_H prints, on a 15 mm label', () => {
    const read = readTemplateText(
      EXAMPLE.replace('size: 12x40', 'size: 15x40').replace('y: 8', 'y: 11'),
      codec,
    )
    if (read.state !== 'ok') throw new Error(JSON.stringify(read))
    expect(pastThePrinter(read.spec, 12.02)).toEqual([
      {
        at: ['items', 2],
        message: 'reaches 13.96 mm across; the printer prints 12.02 mm, the rest stays blank',
      },
    ])
  })
})

describe('the check of a definition', () => {
  it('takes a QR code, a line and a box in their own mapping or beside their key', () => {
    const checked = checkTemplate({
      name: 'T',
      size: '12x40',
      items: [
        { qrcode: null, x: 0, y: 0, size: 12 },
        { line: { x1: 13, y1: 6, x2: 39, y2: 6 } },
        { rect: null, x: 0, y: 0, w: 40, h: 12, width: 0.2 },
      ],
    })
    expect(checked.ok).toBe(true)
  })

  it('finds every problem, each where it is', () => {
    const checked = checkTemplate({
      name: '',
      size: '12 by 40',
      items: [{ text: '{nam}', x: 1, y: 1 }],
      colour: 'red',
    })
    expect(checked.ok ? [] : checked.problems.map((one) => one.at)).toEqual([
      ['colour'],
      ['name'],
      ['size'],
    ])
    const sized = checkTemplate({
      name: 'T',
      size: '12x40',
      items: [
        { text: '{nam}', x: 1, y: 1, align: 'middle' },
        { qrcode: { x: 30, y: 0, size: 12 } },
        { text: 'x', x: 1, y: 6, font: 12, lines: 2 },
      ],
    })
    expect(sized.ok ? [] : sized.problems).toEqual([
      {
        at: ['items', 0, 'text'],
        message:
          'unknown field {nam}: use {code}, {name}, {place}, {path}, {class}, {bought} or {field:Field name}',
      },
      { at: ['items', 0, 'align'], message: 'align is left, center or right' },
      {
        at: ['items', 1, 'qrcode', 'size'],
        message: 'the code ends at 42 mm, past the 40 mm label',
      },
      {
        at: ['items', 2, 'font'],
        message: 'the text ends at 16.16 mm, past the 12 mm label: a smaller font or fewer lines',
      },
    ])
  })

  it('takes a label of any printer’s, up to 1000 mm a side, and names the bounds past them', () => {
    const items = [{ text: 'x', x: 0, y: 0 }]
    for (const size of ['60x40', '12x1000', '1000x10']) {
      const checked = checkTemplate({ name: 'T', size, items })
      expect(checked.ok, size).toBe(true)
    }
    for (const size of ['12x1001', '1001x40', '4x40', '12x9']) {
      const checked = checkTemplate({ name: 'T', size, items })
      expect(checked.ok ? [] : checked.problems, size).toEqual([
        {
          at: ['size'],
          message:
            'size is across × along the tape in mm, as 12x40: 5 to 1000 across, 10 to 1000 along',
        },
      ])
    }
  })

  it('reads the fields in braces, and {{ }} as braces', () => {
    expect(fieldProblem('{code} {name} {place} {class} {bought} {field:Serial number}')).toBeNull()
    expect(fieldProblem('{{not a field}}')).toBeNull()
    expect(fieldProblem('{name')).toBe('a { without its }: write {{ for a brace')
    expect(fieldProblem('name}')).toBe('a } without its {: write }} for a brace')
    expect(fieldProblem('{field:}')).toMatch(/^\{field:…\} names a field/)
  })
})

describe('the fields put in', () => {
  const thing = {
    code: '000-244',
    name: 'Drill',
    place: 'Shelf 2',
    class: 'Power tool',
    bought: '14 Mar 2025',
    fields: { 'serial number': 'SN-4471' },
  }

  it('puts each value in, a class field by its name in any case', () => {
    expect(fillFields('{code} · {name} @ {place} ({class}, {bought})', thing)).toBe(
      '000-244 · Drill @ Shelf 2 (Power tool, 14 Mar 2025)',
    )
    expect(fillFields('S/N {field: Serial Number }', thing)).toBe('S/N SN-4471')
  })

  it('leaves a missing value empty and keeps braces written twice', () => {
    expect(fillFields('{field:Colour}|{place}|{code}', { name: 'x', code: null })).toBe('||')
    expect(fillFields('{{name}} is {name}', thing)).toBe('{name} is Drill')
  })

  it('knows which class fields a template names, to read them first', () => {
    const checked = checkTemplate({
      name: 'T',
      size: '12x40',
      items: [
        { text: '{field:RAM} / {field:CPU}', x: 0, y: 0 },
        { text: '{{field:Not}} {name}', x: 0, y: 5 },
      ],
    })
    if (!checked.ok) throw new Error('does not hold')
    expect(namedFields(checked.spec)).toEqual(['RAM', 'CPU'])
  })
})

describe('the template a print starts with', () => {
  const size = { across: 12, along: 40 }
  const own = [
    { id: 'own-40', name: 'Shelf', size: '12x40' },
    { id: 'own-30', name: 'Small', size: '12x30' },
  ] as never[]

  it('offers the built-in ones and the workspace’s own for the size', () => {
    expect(templateChoices(size, own).map((one) => one.name)).toEqual([
      'QR + code',
      'QR + name + code',
      'QR + name + place',
      'Big code',
      'Name only',
      '3 per label · QR + code',
      'Shelf',
    ])
  })

  it('offers “3 per label” on a roll whose third is 10 mm or more, not on a shorter one', () => {
    const offered = (along: number) =>
      templateChoices({ across: 12, along }, []).some((one) => one.ref === 'builtin:qr-code-3')
    expect([40, 30, 22].map(offered)).toEqual([true, true, false])
    // Picked on a 12 × 40 roll, a 12 × 22 one starts with QR + code.
    expect(
      startingTemplate({ across: 12, along: 22 }, {}, { '12x22': 'builtin:qr-code-3' }, []),
    ).toBe('builtin:qr-code')
  })

  it('is the one last picked in the workspace, else what the device kept before, else QR + code', () => {
    const picked = { '12x40': 'builtin:big-code' }
    expect(startingTemplate(size, { '12x40': 'own-40' }, picked, own)).toBe('builtin:big-code')
    expect(startingTemplate(size, { '12x40': 'own-40' }, {}, own)).toBe('own-40')
    expect(startingTemplate(size, {}, {}, own)).toBe('builtin:qr-code')
    // One gone, or drawn for another size, is passed over.
    expect(startingTemplate(size, { '12x40': 'own-30' }, { '12x40': 'gone' }, own)).toBe(
      'builtin:qr-code',
    )
  })

  it('starts a size or a stock with its built-in one again once the template picked is deleted', () => {
    const shelf = {
      id: 'own-40',
      name: 'Shelf',
      size: '12x40',
      definition: { name: 'Shelf', size: '12x40', items: [{ text: '{name}', x: 1, y: 1 }] },
    } as never
    applyLabelTemplates({
      items: [shelf],
      defaults: { '12x40': 'own-40', 'sheet:a4-3x8': 'own-40' },
    })
    expect(startingTemplate(size)).toBe('own-40')
    expect(startingSheetTemplate('a4-3x8')).toBe('own-40')
    // Redrawn for another size, the sheet stock (which scales it) keeps it.
    keepLabelTemplate({ ...(shelf as object), size: '15x40' } as never)
    expect(startingTemplate(size)).toBe('builtin:qr-code')
    expect(startingSheetTemplate('a4-3x8')).toBe('own-40')

    dropLabelTemplate('own-40')
    expect(startingSheetTemplate('a4-3x8')).toBe('builtin:qr-name-code')
    expect(startingSheetTemplate('a4-3x8', { 'a4-3x8': 'builtin:big-code' })).toBe(
      'builtin:big-code',
    )
  })

  it('writes y as plainly as x, and reads, writes and reads a template back the same', () => {
    const text =
      'name: Shelf\nsize: 12x40\nitems:\n  - qrcode: {x: 0, y: 0, size: 12}\n  - text: "{name}"\n    x: 13\n    y: 0.4\n'
    const first = readTemplateText(text, codec)
    expect(first.state).toBe('ok')
    if (first.state !== 'ok') return
    expect(first.spec.items[1]).toMatchObject({ kind: 'text', x: 13, y: 0.4 })
    const written = stringifyData(inWrittenOrder(first.definition), 'yaml')
    expect(written).toMatch(/^ {4}x: 13\n {4}y: 0\.4$/m)
    expect(written).not.toContain("'y'")
    const again = readTemplateText(written, codec)
    expect(again.state === 'ok' && again.definition).toEqual(first.definition)
    expect(stringifyData(inWrittenOrder(first.definition), 'yaml')).toBe(written)
  })

  it('duplicates a built-in one as YAML that reads back as the same template', () => {
    const spec = builtinTemplate('qr-name-code', size, 12.02)
    const yaml = stringifyData(templateDefinition(spec), 'yaml')
    const read = readTemplateText(yaml, codec)
    expect(read.state).toBe('ok')
    if (read.state === 'ok') expect(read.spec.items).toEqual(spec.items)
  })

  it('duplicates “3 per label” as YAML that keeps its repeat, its items each in a slot', () => {
    const spec = builtinTemplate('qr-code-3', size, 12.02)
    const yaml = stringifyData(inWrittenOrder(templateDefinition(spec)), 'yaml')
    expect(yaml).toMatch(/^size: 12x40\nrepeat: 3\nitems:/m)
    const read = readTemplateText(yaml, codec)
    expect(read.state === 'ok' && read.spec.repeat).toBe(3)
    if (read.state === 'ok') expect(read.spec.items).toEqual(spec.items)
  })
})
