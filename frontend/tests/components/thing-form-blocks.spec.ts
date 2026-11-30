// The Thing form's class and custom-field blocks, without mounting the form:
// which class blocks it shows, what taking one off clears, and what Save sends
// (only the classes and values that changed; a folded block is not checked).
import { describe, expect, it } from 'vitest'
import type { AppliedClass, Thing, ThingClass } from '../../src/api/contracts'
import { emptyDraft } from '../../src/lib/thingForm'
import {
  changedValues,
  classChanges,
  classCleared,
  formClasses,
  formErrors,
  openingValues,
  refusedField,
  savedValues,
} from '../../src/lib/thingFormBlocks'

const field = (id: string, type = 'text', value: string | null = null, count = 0) => ({
  id,
  name: id.toUpperCase(),
  type,
  unit: null,
  required: false,
  value,
  slot: type === 'item' ? { count } : null,
})

const server = {
  id: 'server',
  name: 'Server',
  fields: [field('host', 'text', 'eva-02'), field('ram', 'item', null, 2), field('cpu', 'item')],
} as unknown as AppliedClass
const lens = {
  id: 'lens',
  name: 'Lens',
  fields: [field('mount'), field('cap', 'item')],
} as unknown as ThingClass

describe('the class blocks', () => {
  it('shows the carried classes first, then the picked ones, each once', () => {
    // The workspace's list has Server too: the carried block is not added again.
    const blocks = formClasses([server], ['server', 'lens', 'gone'], [server as never, lens])
    expect(blocks.map((block) => [block.id, block.applied])).toEqual([
      ['server', true],
      ['lens', false],
    ])
    expect(blocks[0]).toMatchObject({
      name: 'Server',
      fields: [{ id: 'host' }],
      slots: ['RAM', 'CPU'],
      stored: { host: 'eva-02' },
      inSlots: 2,
    })
    expect(blocks[1]).toMatchObject({
      name: 'Lens',
      fields: [{ id: 'mount' }],
      slots: ['CAP'],
      stored: {},
    })
  })

  it('shows a class that classes here extend once, under the first that brings it, as the server does', () => {
    // Storage (Capacity); SSD and HDD extend it.
    const ref = { id: 'storage', name: 'Storage' }
    const capacity = { ...field('capacity'), default: '4' }
    const storage = { ...ref, parent: null, inherited_fields: [], fields: [capacity] }
    const extending = (id: string, own: string) =>
      ({
        id,
        name: id.toUpperCase(),
        parent: ref,
        inherited_fields: [{ ...capacity, from_class: ref }],
        fields: [field(own)],
      }) as unknown as ThingClass
    const ssd = extending('ssd', 'tbw')
    const hdd = extending('hdd', 'rpm')
    const catalog = [storage as unknown as ThingClass, ssd, hdd]
    const fieldIds = (blocks: ReturnType<typeof formClasses>) =>
      blocks.map((block) => [block.id, block.fields.map((one) => one.id)])

    // Two picked classes extending Storage: Capacity under the first only.
    expect(fieldIds(formClasses([], ['ssd', 'hdd'], catalog))).toEqual([
      ['ssd', ['capacity', 'tbw']],
      ['hdd', ['rpm']],
    ])
    expect(formClasses([], ['ssd'], catalog)[0]?.stored).toEqual({ capacity: '4' })
    // Storage picked with SSD, either side: no block of its own.
    for (const picked of [
      ['ssd', 'storage'],
      ['storage', 'ssd'],
    ])
      expect(fieldIds(formClasses([], picked, catalog)), picked.join()).toEqual([
        ['ssd', ['capacity', 'tbw']],
      ])

    // The Thing carries SSD, Capacity in its block: Storage or HDD picked brings no second one.
    const carried = {
      id: 'ssd',
      name: 'SSD',
      fields: [{ ...field('capacity', 'text', '4'), from_class: ref }, field('tbw', 'text', '600')],
    } as unknown as AppliedClass
    expect(fieldIds(formClasses([carried], ['ssd', 'storage'], catalog))).toEqual([
      ['ssd', ['capacity', 'tbw']],
    ])
    expect(fieldIds(formClasses([carried], ['ssd', 'hdd'], catalog))).toEqual([
      ['ssd', ['capacity', 'tbw']],
      ['hdd', ['rpm']],
    ])
    // The Thing carries Storage itself: SSD picked brings its own fields only.
    const own = { id: 'storage', name: 'Storage', fields: [field('capacity', 'text', '4')] }
    expect(
      fieldIds(formClasses([own as unknown as AppliedClass], ['storage', 'ssd'], catalog)),
    ).toEqual([
      ['storage', ['capacity']],
      ['ssd', ['tbw']],
    ])
  })

  it('folds a class picked with one that extends it two levels down', () => {
    // NVMe extends SSD, SSD extends Storage.
    const storageRef = { id: 'storage', name: 'Storage' }
    const ssdRef = { id: 'ssd', name: 'SSD' }
    const cap = { ...field('cap'), from_class: storageRef }
    const tbw = { ...field('tbw'), from_class: ssdRef }
    const catalog = [
      { ...storageRef, parent: null, inherited_fields: [], fields: [field('cap')] },
      { ...ssdRef, parent: storageRef, inherited_fields: [cap], fields: [field('tbw')] },
      {
        id: 'nvme',
        name: 'NVMe',
        parent: ssdRef,
        inherited_fields: [cap, tbw],
        fields: [field('lanes')],
      },
    ] as unknown as ThingClass[]
    for (const picked of [
      ['nvme', 'storage'],
      ['storage', 'nvme'],
      ['storage', 'ssd', 'nvme'],
    ])
      expect(
        formClasses([], picked, catalog).map((block) => [
          block.id,
          block.fields.map((one) => one.id),
        ]),
        picked.join(),
      ).toEqual([['nvme', ['cap', 'tbw', 'lanes']]])
  })

  it('says what taking a class off clears: its filled values and the Things in its slots', () => {
    const [block] = formClasses([server], ['server'], [])
    expect(classCleared(block!, { host: 'eva-02' })).toBe(
      '1 value cleared · 2 things leave its slots',
    )
    expect(classCleared(block!, { host: '  ' })).toBe('2 things leave its slots')
    const [picked] = formClasses([], ['lens'], [lens])
    expect(classCleared(picked!, {})).toBe('')
  })
})

describe('what Save sends', () => {
  it('names only the classes taken off or added', () => {
    expect(classChanges(['server', 'phone'], ['phone', 'lens'])).toEqual({
      remove_class_ids: ['server'],
      add_class_ids: ['lens'],
    })
    expect(classChanges(['server'], ['server'])).toEqual({})
  })

  it('sends the values that changed, trimmed, an emptied one as null', () => {
    const groups = [
      {
        fields: [{ id: 'host', name: 'Host', type: 'text', required: false }],
        stored: { host: 'eva-02' },
      },
      {
        fields: [
          { id: 'colour', name: 'Colour', type: 'text', required: false },
          { id: 'size', name: 'Size', type: 'text', required: false },
          { id: 'fit', name: 'Fit', type: 'text', required: false },
        ],
        stored: { colour: 'Black', size: 'M' },
      },
    ]
    expect(changedValues({ host: ' eva-02 ', colour: '', size: 'L', fit: '' }, groups)).toEqual([
      { field_id: 'colour', value: null },
      { field_id: 'size', value: 'L' },
    ])
  })

  it('does not check the fields of a block taken off', () => {
    const draft = { ...emptyDraft(''), quantity: -1, price: 'abc' }
    expect(Object.keys(formErrors(draft, { details: false, purchase: false })).sort()).toEqual([
      'currency',
      'price',
      'quantity',
    ])
    expect(Object.keys(formErrors(draft, { details: true, purchase: true }))).toEqual([])
  })

  it('counts a field typed into and emptied again as no change', () => {
    const thing = {
      builtin_fields: { details: [field('colour', 'text', 'Black')], purchase: [] },
      applied_classes: [server],
    } as unknown as Thing
    const opening = openingValues(thing)
    expect(opening).toEqual({ colour: 'Black', host: 'eva-02' })
    expect(savedValues({ ...opening, mount: '  ' })).toEqual(savedValues(opening))
    expect(openingValues(null)).toEqual({})
  })
})

describe('a value the server refused', () => {
  const fields = [field('vram', 'number')]

  it('says a number has more decimals than the field keeps, not that it is no number', () => {
    const detail = {
      code: 'thing.invalid_number',
      params: { field: 'VRAM', field_id: 'vram', decimals: 6 },
    }
    expect(refusedField(fields, detail)?.message).toBe('VRAM keeps at most 6 decimals')
  })

  it('says a value that does not read as a number must be one', () => {
    const detail = { code: 'thing.invalid_number', params: { field: 'VRAM', field_id: 'vram' } }
    expect(refusedField(fields, detail)?.message).toBe('VRAM must be a number')
  })
})
