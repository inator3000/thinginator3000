// The name a class's template gives a Thing nobody named, as the form and the
// class editor show it before anything is saved: the server's rules
// (docs/name-templates.md), the same cases as backend tests/test_name_templates.py.
import { describe, expect, it } from 'vitest'
import { templateError, templatePreview } from '../../src/lib/classes'
import { renameTokens, renderName, unknownTokens } from '../../src/lib/nameTemplates'

const FIELDS = [
  { name: 'Capacity', type: 'number', unit: 'TB' },
  { name: 'BIOS version', type: 'text' },
  { name: 'ECC', type: 'boolean' },
  { name: 'Bays', type: 'item' },
]
const COLUMNS = { manufacturer: 'WD', model: 'Red' }

function name(template: string | null, values: Record<string, string> = {}, columns = COLUMNS) {
  return renderName(template, 'HDD', columns, FIELDS, values)
}

describe('renderName', () => {
  it('writes values with their units and leaves out empty tokens', () => {
    expect(name('{class} {maker} {model} {capacity}', { Capacity: '4' })).toBe('HDD WD Red 4 TB')
    expect(name('{Maker} {BIOS  Version}', { 'BIOS version': '1.2' })).toBe('WD 1.2')
    expect(name('{class} {capacity} ({bios version}) - {model}')).toBe('HDD - Red')
    expect(name('{capacity} - {model}')).toBe('Red')
    expect(name('{class} {ECC}', { ECC: 'true' })).toBe('HDD ECC')
    expect(name('{class} {ECC}', { ECC: 'false' })).toBe('Untitled HDD')
  })

  it('uses the default template, and says Untitled when nothing is filled in', () => {
    expect(name(null)).toBe('HDD WD Red')
    expect(name('  ')).toBe('HDD WD Red')
    expect(name('{class} {maker} {model}', {}, { manufacturer: '', model: '' })).toBe(
      'Untitled HDD',
    )
    expect(renderName(null, null, {}, [], {})).toBe('Untitled thing')
    expect(renderName(null, null, COLUMNS, [], {})).toBe('WD Red')
    expect(name('{class}', {}, { manufacturer: '', model: '' })).toBe('HDD')
    // A slot is no token: it names nothing.
    expect(name('{class} {Bays}', {}, { manufacturer: '', model: '' })).toBe('Untitled HDD')
  })
})

describe('tokens', () => {
  it('names the tokens that are not fields of the class, each once', () => {
    expect(unknownTokens('{class} {maker} {serial} {capacity} {bios version}', FIELDS)).toEqual([])
    expect(unknownTokens('{class} {Speed} {speed} {Bays}', FIELDS)).toEqual(['Speed', 'Bays'])
  })

  it('follows a renamed field, never a built-in token', () => {
    expect(renameTokens('{class} {CAPACITY} {model}', { Capacity: 'Size' })).toBe(
      '{class} {Size} {model}',
    )
    expect(renameTokens('{model}', { Model: 'Type' })).toBe('{model}')
  })

  it('says which tokens a class draft cannot fill', () => {
    const draft = {
      name_template: '{class} {Rpm} {Speed}',
      fields: [{ name: 'Capacity', type: 'number' as const }],
    }
    expect(templateError(draft as never)).toBe('{Rpm}, {Speed} are not fields of this class')
    expect(templateError({ ...draft, name_template: '{class} {capacity}' } as never)).toBe('')
  })
})

describe('templatePreview', () => {
  const draft = {
    name: 'HDD',
    name_template: '{class} {maker} {Capacity}',
    fields: [{ id: 'f1', name: 'Capacity', type: 'number', unit: 'TB' }],
  }

  it('names a thing of the class with its own values', () => {
    const thing = {
      name: 'Backup disk',
      manufacturer: 'Seagate',
      model: null,
      serial_number: null,
      applied_classes: [{ id: 'c1', fields: [{ id: 'f1', value: '8' }] }],
    }
    expect(templatePreview(draft as never, thing as never, 'c1')).toEqual({
      label: 'Example, Backup disk:',
      name: 'HDD Seagate 8 TB',
    })
  })

  it('uses sample values when the class has no thing yet', () => {
    expect(templatePreview(draft as never, null, null)).toEqual({
      label: 'Example:',
      name: 'HDD Acme 2 TB',
    })
  })
})

describe('as the server stores it', () => {
  it('writes a number without its trailing zeros, as the saved name has it', () => {
    expect(name('{class} {capacity}', { Capacity: '4.50' })).toBe('HDD 4.5 TB')
    expect(name('{class} {capacity}', { Capacity: '8.000' })).toBe('HDD 8 TB')
    expect(name('{class} {capacity}', { Capacity: '12' })).toBe('HDD 12 TB')
  })

  it('compares tokens and field names in any case the server does, whatever the locale', () => {
    const fields = [{ name: 'Straße', type: 'text' }]
    expect(unknownTokens('{STRASSE} {strasse}', fields)).toEqual([])
    expect(renderName('{STRASSE}', null, {}, fields, { Straße: 'Main' })).toBe('Main')
  })
})
