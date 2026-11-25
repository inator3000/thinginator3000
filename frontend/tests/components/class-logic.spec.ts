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

  it('points a template slot at the existing classes of its names, else at any thing', () => {
    const server = CLASS_TEMPLATES.find((template) => template.name === 'Server')
    if (!server) throw new Error('no Server template')
    const draft = draftFromTemplate(server, [{ id: 'c-mem', name: 'memory MODULE' }])
    const accepts = Object.fromEntries(draft.fields.map((field) => [field.name, field.accepts]))
    expect(accepts.RAM).toEqual(['c-mem'])
    expect(accepts.Storage).toEqual([])
  })

  it('lets a storage slot accept every drive class that exists, in the template order', () => {
    const server = CLASS_TEMPLATES.find((template) => template.name === 'Server')
    if (!server) throw new Error('no Server template')
    const existing = [
      { id: 'c-nvme', name: 'NVMe' },
      { id: 'c-hdd', name: 'hdd' },
      { id: 'c-ssd', name: 'SSD' },
    ]
    const storage = draftFromTemplate(server, existing).fields.find((f) => f.name === 'Storage')
    expect(storage?.accepts).toEqual(['c-ssd', 'c-hdd', 'c-nvme'])
    // Saved as the list it shows.
    const payload = classPayload({ name: 'Server', description: '', fields: [storage!] })
    expect(payload.fields[0]).toMatchObject({ accepts_class_ids: ['c-ssd', 'c-hdd', 'c-nvme'] })
  })

  it('gives a Server a cooler per CPU and fans, a Desktop PC a cooler, case fans and PCIe cards', () => {
    const slots = (name: string) => {
      const template = CLASS_TEMPLATES.find((item) => item.name === name)
      if (!template) throw new Error(`no ${name} template`)
      const fields = draftFromTemplate(template, []).fields.filter((f) => f.type === 'item')
      return Object.fromEntries(fields.map((field) => [field.name, [field.min, field.max]]))
    }
    const server = slots('Server')
    expect(server['CPU cooler']).toEqual([0, server.CPU?.[1]])
    expect(server.Fans).toEqual([0, null])
    const desktop = slots('Desktop PC')
    expect(desktop['CPU cooler']).toEqual([0, 1])
    expect(desktop['Case fans']).toEqual([0, null])
    expect(desktop['PCIe cards']).toEqual([0, null])
    // A Desktop PC's network card is one of its PCIe cards, not a slot of its own.
    expect(desktop['Network card']).toBeUndefined()
  })

  it('names one class, two or more as a choice', () => {
    expect(orList([])).toBe('')
    expect(orList(['SSD'])).toBe('SSD')
    expect(orList(['SSD', 'HDD'])).toBe('SSD or HDD')
    expect(orList(['SSDs', 'HDDs', 'NVMes'], 'and')).toBe('SSDs, HDDs and NVMes')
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
