// What the class editor sends and what a Thing's page draws from a class:
// a field keeps only the settings of its type, templates point their slots at
// classes that exist, and empty optional slots fold into one quiet line.
import { describe, expect, it } from 'vitest'
import type { ThingField } from '../../src/api/contracts'
import {
  CLASS_TEMPLATES,
  classDraftErrors,
  classPayload,
  draftFromTemplate,
  emptyField,
  pluralName,
  slotCount,
  slotGroups,
  slotPreview,
} from '../../src/lib/classes'
import { describeEvent } from '../../src/lib/things'

function slotField(name: string, slot: Partial<NonNullable<ThingField['slot']>>): ThingField {
  return {
    id: name,
    name,
    type: 'item',
    unit: null,
    required: false,
    value: null,
    missing: false,
    slot: {
      min: 0,
      max: null,
      class_min: 0,
      class_max: null,
      overridden: false,
      count: 0,
      missing: 0,
      free: null,
      accepts_class: null,
      children: [],
      off_class_ids: [],
      ...slot,
    },
  }
}

describe('the class editor', () => {
  it('sends only the settings of each field type', () => {
    const text = { ...emptyField('text'), name: ' Hostname ', required: true, unit: 'x' }
    const slot = { ...emptyField('item'), name: 'RAM', min: 2, max: 1, accepts: 'c-mem' }
    expect(classPayload({ name: ' Server ', description: ' ', fields: [text, slot] })).toEqual({
      name: 'Server',
      description: null,
      fields: [
        { name: 'Hostname', type: 'text', required: true, unit: null },
        // A max below the minimum would be refused: it rises to the minimum.
        { name: 'RAM', type: 'item', min: 2, max: 2, accepts_class_id: 'c-mem' },
      ],
    })
  })

  it('names what stops a save', () => {
    const a = { ...emptyField(), name: 'Size' }
    const b = { ...emptyField(), name: ' size ' }
    const c = emptyField()
    const errors = classDraftErrors({ name: '', description: '', fields: [a, b, c] })
    expect(errors.name).toBeTruthy()
    expect(errors[a.key]).toBeUndefined()
    expect(errors[b.key]).toBe('Another field has this name')
    expect(errors[c.key]).toBe('Name the field')
  })

  it('points a template slot at the existing class of that name, else at any thing', () => {
    const server = CLASS_TEMPLATES.find((template) => template.name === 'Server')
    if (!server) throw new Error('no Server template')
    const draft = draftFromTemplate(server, [{ id: 'c-mem', name: 'memory MODULE' }])
    const accepts = Object.fromEntries(draft.fields.map((field) => [field.name, field.accepts]))
    expect(accepts.RAM).toBe('c-mem')
    expect(accepts.Storage).toBeNull()
  })

  it('starts a Server and a Desktop PC with motherboard, PSU and case slots', () => {
    for (const name of ['Server', 'Desktop PC']) {
      const template = CLASS_TEMPLATES.find((item) => item.name === name)
      if (!template) throw new Error(`no ${name} template`)
      const slots = draftFromTemplate(template, []).fields.filter((field) => field.type === 'item')
      const byName = Object.fromEntries(slots.map((field) => [field.name, [field.min, field.max]]))
      // One board, needed; one case at most, optional; a PSU, needed.
      expect(byName.Motherboard).toEqual([1, 1])
      expect(byName.Case).toEqual([0, 1])
      expect(byName.PSU?.[0]).toBe(1)
    }
  })

  it('says what a Thing sees of a slot', () => {
    expect(slotPreview(1, null)).toBe('1 required slot, unlimited')
    expect(slotPreview(0, 2)).toBe('optional, up to 2')
    expect(slotPreview(1, 1)).toBe('1 required slot, no more')
    expect(slotPreview(0, null)).toBe('optional, unlimited')
  })
})

describe("a Thing's class block", () => {
  it('draws filled and short slots, and folds empty optional ones', () => {
    const groups = slotGroups([
      slotField('CPU', { count: 1, max: 1 }),
      slotField('PSU', { min: 1, missing: 1 }),
      slotField('GPU', {}),
    ])
    expect(groups.shown.map((field) => field.name)).toEqual(['CPU', 'PSU'])
    expect(groups.quiet.map((field) => field.name)).toEqual(['GPU'])
  })

  it('counts against the max, or just counts', () => {
    expect(slotCount(slotField('RAM', { count: 2, max: 4 }).slot!)).toBe('2 of 4')
    expect(slotCount(slotField('Storage', { count: 2, min: 1 }).slot!)).toBe('2')
  })

  it('names a group of things of a class', () => {
    expect(pluralName('Memory module')).toBe('Memory modules')
    expect(pluralName('Lens')).toBe('Lenses')
  })

  it('reads slot history as sentences', () => {
    const filled = describeEvent({
      event_type: 'slot_filled',
      payload: { field: { id: 'f', name: 'RAM' }, child: { id: 'c', name: 'Kingston' } },
    })
    expect(filled).toMatchObject({ kind: 'slot', title: 'Installed Kingston', meta: 'RAM' })
    const removed = describeEvent({
      event_type: 'class_removed',
      payload: { class: { id: 'k', name: 'Server' }, dropped_values: 2, cleared_slots: 1 },
    })
    expect(removed.title).toBe('No longer a Server')
    expect(removed.meta).toBe('2 values dropped · 1 out of its slots')
  })

  it("tells a Thing's own history which slot it went into or left", () => {
    const shelf = { id: 's', name: 'Shelf' }
    const eva = { id: 'e', name: 'eva-02' }
    const ram = { id: 'f', name: 'RAM' }
    expect(
      describeEvent({
        event_type: 'moved',
        payload: { from: shelf, to: eva, slot: { from: null, to: ram } },
      }).meta,
    ).toBe('from Shelf · into RAM')
    expect(
      describeEvent({
        event_type: 'moved',
        payload: { from: eva, to: shelf, slot: { from: ram, to: null } },
      }).meta,
    ).toBe('from eva-02 · out of RAM')
    expect(describeEvent({ event_type: 'created', payload: { parent: eva, slot: ram } }).meta).toBe(
      'in eva-02 · into RAM',
    )
  })
})
