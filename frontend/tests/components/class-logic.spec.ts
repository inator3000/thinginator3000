// What the class editor sends and what a Thing's page draws from a class:
// a field keeps only the settings of its type, and empty optional slots fold
// into one quiet line.
import { describe, expect, it } from 'vitest'
import type { ThingField } from '../../src/api/contracts'
import {
  classDraftErrors,
  refusalText,
  classPayload,
  emptyField,
  orList,
  pluralName,
  slotCount,
  slotGroups,
  slotPreview,
} from '../../src/lib/classes'
import { describeEvent } from '../../src/lib/thingEvents'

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
      accepts_classes: [],
      children: [],
      off_class_ids: [],
      ...slot,
    },
  }
}

describe('the class editor', () => {
  it('sends only the settings of each field type', () => {
    const text = { ...emptyField('text'), name: ' Hostname ', required: true, unit: 'x' }
    const slot = { ...emptyField('item'), name: 'RAM', min: 2, max: 1, accepts: ['c-mem'] }
    expect(classPayload({ name: ' Server ', description: ' ', fields: [text, slot] })).toEqual({
      name: 'Server',
      description: null,
      name_template: null,
      fields: [
        {
          name: 'Hostname',
          type: 'text',
          required: true,
          unit: null,
          default: null,
          follows: null,
        },
        // A max below the minimum would be refused: it rises to the minimum.
        { name: 'RAM', type: 'item', min: 2, max: 2, accepts_class_ids: ['c-mem'] },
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

  it('refuses the names the search keeps for Details and Purchase', () => {
    const named = (name: string) => classDraftErrors({ name, description: '', fields: [] }).name
    expect(named('Details')).toBe('Reserved for the built-in Details section')
    expect(named(' DETAILS! ')).toBe('Reserved for the built-in Details section')
    expect(named('purchase')).toBe('Reserved for the built-in Purchase & warranty section')
    expect(named('Detail rig')).toBeUndefined()
    expect(named('Purchase & warranty')).toBeUndefined()
  })

  it('names one class, two or more as a choice', () => {
    expect(orList([])).toBe('')
    expect(orList(['SSD'])).toBe('SSD')
    expect(orList(['SSD', 'HDD'])).toBe('SSD or HDD')
    expect(orList(['SSDs', 'HDDs', 'NVMes'], 'and')).toBe('SSDs, HDDs and NVMes')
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

  it("says what a Thing's slot is of in new entries, and older ones as they read", () => {
    const computer = { id: 'k', name: 'Computer' }
    const pc = { id: 'p', name: 'Gaming PC' }
    const slot = (id: string, name: string, parent?: typeof pc) => ({
      id,
      name,
      class: computer,
      ...(parent ? { parent } : {}),
    })
    const changed = (from: unknown, to: unknown, reason?: string) =>
      describeEvent({ event_type: 'slot_changed', payload: { from, to, reason } })

    // Written with the parent.
    expect(changed(null, slot('r', 'RAM', pc))).toMatchObject({
      kind: 'slot',
      title: 'Fills RAM of Gaming PC',
      meta: '',
    })
    expect(changed(slot('r', 'RAM', pc), null).title).toBe('Out of RAM of Gaming PC')
    expect(changed(slot('r', 'RAM', pc), null, 'class_removed')).toMatchObject({
      title: 'Out of RAM of Gaming PC',
      meta: 'its class was removed',
    })
    // The same Thing on both sides: the old slot stays short.
    expect(changed(slot('g', 'GPU', pc), slot('r', 'RAM', pc))).toMatchObject({
      title: 'Fills RAM of Gaming PC',
      meta: 'was GPU',
    })
    // A slot of another Thing is said in full.
    const other = slot('g', 'GPU', { id: 'q', name: 'Old PC' })
    expect(changed(other, slot('r', 'RAM', pc)).meta).toBe('was GPU of Old PC')

    // Older entries hold no parent: they read as they always did, the class unsaid.
    expect(changed(null, slot('r', 'RAM'))).toMatchObject({ title: 'Fills RAM', meta: '' })
    expect(changed(slot('r', 'RAM'), null, 'field_removed')).toMatchObject({
      title: 'Out of RAM',
      meta: 'the slot was deleted',
    })
    expect(changed(slot('g', 'GPU'), slot('r', 'RAM')).meta).toBe('was GPU')
    const bay = { id: 'g', name: 'Bay', class: { id: 's', name: 'Server' } }
    expect(changed(bay, slot('r', 'RAM')).meta).toBe('was Bay')
    expect(changed(null, { id: 'r', name: 'RAM' }).title).toBe('Fills RAM')
    expect(changed(null, null).title).toBe('Out of its slot')
  })

  it('links the Thing a slot is of while it is still there', () => {
    const pc = { id: 'p', name: 'Gaming PC' }
    const ram = { id: 'r', name: 'RAM', parent: pc }
    const entry = (from: unknown, to: unknown, linkable: string[]) =>
      describeEvent({
        event_type: 'slot_changed',
        payload: { from, to },
        linkable_thing_ids: linkable,
      })

    expect(entry(null, ram, ['p'])).toMatchObject({
      title: 'Fills RAM of Gaming PC',
      parts: [{ text: 'Fills RAM of ' }, { text: 'Gaming PC', to: '/things/p' }],
    })
    expect(entry(ram, null, ['p']).parts).toEqual([
      { text: 'Out of RAM of ' },
      { text: 'Gaming PC', to: '/things/p' },
    ])
    // Deleted since (or never in this workspace): its name, and no link.
    const gone = entry(null, ram, [])
    expect(gone.title).toBe('Fills RAM of Gaming PC')
    expect(gone.parts).toBeUndefined()
    // An older entry names no Thing to link.
    expect(entry(null, { id: 'r', name: 'RAM' }, ['p']).parts).toBeUndefined()
  })
})

// A refused Save is said in words even when no input on the page shows the error.
describe('refusalText', () => {
  it('says an error no field shows, by its own text', () => {
    expect(refusalText({ parent_id: 'Pick a class it can extend' }, [])).toBe(
      'Not saved. This form: Pick a class it can extend',
    )
  })

  it('names the first place the page shows, and how many there are', () => {
    const fields = [
      { key: 'k1', name: '' },
      { key: 'k2', name: 'Size' },
    ]
    expect(refusalText({ k2: 'Another field has this name', name_template: 'x' }, fields)).toBe(
      'Not saved: 2 things to fix. Name template: x',
    )
    expect(refusalText({ k1: 'Name the field' }, fields)).toBe('Not saved. Field 1: Name the field')
  })
})
