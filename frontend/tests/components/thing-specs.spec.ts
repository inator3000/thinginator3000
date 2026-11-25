// What the Thing page's cards make of a Thing, without mounting the page: the
// fields a workspace hides leave the cards, empty ones show in edit mode only
// (the required ones first), the purchase card lists what it can record, and the
// "Inside" count leaves out the Things installed in slots.
import { describe, expect, it } from 'vitest'
import type { AppliedClass, Thing, ThingField } from '../../src/api/contracts'
import {
  detailSpecs,
  firstFocus,
  insideCountText,
  lineTotalParts,
  purchaseFields,
  purchaseFocusFor,
  shownSpecs,
  showsInside,
  thingMenu,
  thingWarranty,
} from '../../src/lib/thingSpecs'
import { placePathOptions } from '../../src/lib/things'
import type { ActionMenuOption } from '@inator/ui-kit/v2'

function thing(overrides: Partial<Thing> = {}): Thing {
  return {
    id: '019f0000-0000-7000-8000-0000000000a1',
    parent_id: null,
    name: 'Drill',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    serial_number: null,
    purchased_at: null,
    price: null,
    currency: null,
    vendor: null,
    warranty_until: null,
    tags: [],
    notes: null,
    path: [],
    children_count: 0,
    descendants_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    applied_classes: [],
    details_shown: true,
    hidden_fields: [],
    builtin_fields: { details: [], purchase: [] },
    purchase_shown: true,
    slot: null,
    cover: null,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
    ...overrides,
  } as Thing
}

function field(name: string, value: string | null, required = false): ThingField {
  return {
    id: `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`,
    name,
    type: 'text',
    unit: null,
    required,
    value,
  } as ThingField
}

describe('the Details card', () => {
  it('shows the filled fields and leaves out the ones the workspace hides', () => {
    const specs = detailSpecs(
      thing({
        manufacturer: 'Makita',
        model: 'DHP482',
        quantity: 3,
        hidden_fields: ['serial_number', 'model'],
        builtin_fields: { details: [field('Voltage', '18 V')], purchase: [] },
      }),
    )
    expect(specs.map((spec) => [spec.label, spec.value])).toEqual([
      ['Quantity', '×3'],
      ['Manufacturer', 'Makita'],
      ['Voltage', '18 V'],
    ])
  })

  it("lists built-in and custom fields in the workspace's order, Quantity first by default", () => {
    const voltage = field('Voltage', '18 V')
    const base = {
      manufacturer: 'Makita',
      model: 'DHP482',
      builtin_fields: { details: [voltage], purchase: [] },
    }
    expect(detailSpecs(thing(base)).map((spec) => spec.label)).toEqual([
      'Quantity',
      'Manufacturer',
      'Model',
      'Serial number',
      'Voltage',
    ])
    const ordered = thing({
      ...base,
      builtin_order: {
        details: ['model', voltage.id, 'quantity', 'manufacturer', 'serial_number'],
        purchase: [],
      },
    })
    expect(detailSpecs(ordered).map((spec) => spec.label)).toEqual([
      'Model',
      'Voltage',
      'Quantity',
      'Manufacturer',
      'Serial number',
    ])
    // An order that leaves fields out still lists them: a built-in one at its
    // default place, a custom one at the end.
    const older = thing({
      ...base,
      builtin_order: { details: ['serial_number', 'model'], purchase: [] },
    })
    expect(detailSpecs(older).map((spec) => spec.label)).toEqual([
      'Quantity',
      'Manufacturer',
      'Serial number',
      'Model',
      'Voltage',
    ])
  })

  it('shows the filled fields in view mode, and in edit mode every one, the required empty first', () => {
    const specs = detailSpecs(
      thing({
        manufacturer: 'Uniqlo',
        builtin_fields: {
          details: [field('Colour', null), field('Size', null, true), field('Fit', 'Slim')],
          purchase: [],
        },
      }),
    )
    expect(shownSpecs(specs, false).map((spec) => spec.label)).toEqual([
      'Quantity',
      'Manufacturer',
      'Fit',
    ])
    expect(shownSpecs(specs, true).map((spec) => spec.label)).toEqual([
      'Quantity',
      'Manufacturer',
      'Fit',
      'Size',
      'Model',
      'Serial number',
      'Colour',
    ])
  })

  it("opens the form at the card's first field, quantity when it shows nothing else", () => {
    expect(firstFocus(detailSpecs(thing()))).toBe('quantity')
    const moved = thing({
      builtin_order: {
        details: ['manufacturer', 'model', 'quantity', 'serial_number'],
        purchase: [],
      },
      hidden_fields: ['manufacturer'],
    })
    expect(firstFocus(detailSpecs(moved))).toBe('model')
    expect(firstFocus([])).toBe('quantity')
  })
})

describe('the Purchase & warranty card', () => {
  it('lists the shown fields with their values, the custom ones last', () => {
    const fields = purchaseFields(
      thing({
        purchased_at: '2024-03-02',
        price: '1299.00',
        currency: 'USD',
        link: 'https://example.com/p/1',
        hidden_fields: ['vendor'],
        builtin_fields: { details: [], purchase: [field('Receipt', 'R-17')] },
      }),
    )
    expect(fields.map((spec) => [spec.label, spec.value, spec.focus])).toEqual([
      ['Bought', '2 Mar 2024', 'purchased_at'],
      ['Warranty', null, 'warranty_until'],
      ['Link', 'https://example.com/p/1', 'link'],
      ['Price', '$1,299', 'price'],
      ['Receipt', 'R-17', expect.stringMatching(/^field:/)],
    ])
    // Nothing recorded: every field is empty, so view mode shows none of them.
    expect(purchaseFields(thing()).map((spec) => spec.value)).toEqual([
      null,
      null,
      null,
      null,
      null,
    ])
    expect(shownSpecs(purchaseFields(thing()), false)).toEqual([])
  })

  it("opens the form at the card's first field, the price when it shows nothing else", () => {
    expect(purchaseFocusFor(thing())).toBe('purchased_at')
    expect(purchaseFocusFor(thing({ hidden_fields: ['purchased_at'] }))).toBe('warranty_until')
    const bare = ['purchased_at', 'warranty_until', 'vendor', 'link']
    expect(purchaseFocusFor(thing({ hidden_fields: bare }))).toBe('price')
  })

  it('follows a price for more than one piece with the line total', () => {
    expect(lineTotalParts(thing({ price: '4199', currency: 'UAH', quantity: 3 }))).toEqual({
      times: '× 3 =',
      total: expect.stringContaining('12,597'),
    })
    expect(lineTotalParts(thing({ price: '4199', currency: 'UAH', quantity: 1 }))).toBeNull()
  })

  it('has no warranty line once the workspace hides warranties', () => {
    const today = new Date(2026, 9, 26)
    expect(thingWarranty(thing({ warranty_until: '2026-11-05' }), today)?.text).toBe('10 days left')
    expect(
      thingWarranty(
        thing({ warranty_until: '2026-11-05', hidden_fields: ['warranty_until'] }),
        today,
      ),
    ).toBeNull()
  })
})

describe('the Inside card', () => {
  const server = (installed: number) =>
    ({
      id: 'cls',
      name: 'Server',
      fields: [{ ...field('RAM', null), type: 'item', slot: { count: installed } }],
    }) as unknown as AppliedClass

  it('counts the Things inside that are not installed in a slot', () => {
    expect(
      insideCountText(
        thing({ children_count: 5, descendants_count: 5, applied_classes: [server(2)] }),
      ),
    ).toBe('3')
    expect(insideCountText(thing({ children_count: 2, descendants_count: 7 }))).toBe(
      '2 · 7 incl. nested',
    )
    expect(insideCountText(thing({ children_count: 2, applied_classes: [server(2)] }))).toBe('')
  })

  it('shows on a place, and elsewhere only with loose Things inside', () => {
    expect(showsInside(thing({ is_place: true }))).toBe(true)
    expect(showsInside(thing({ children_count: 2, applied_classes: [server(2)] }))).toBe(false)
    expect(showsInside(thing({ children_count: 1 }))).toBe(true)
  })
})

describe('the page menu', () => {
  // What the ⋯ menu can choose: rows and the rows under "Mark as".
  const keys = (options: ActionMenuOption[]): string[] =>
    options.flatMap((option) =>
      'type' in option ? [] : [option.key as string, ...keys(option.children ?? [])],
    )

  it('offers every status but the current one, under one "Mark as" row', () => {
    for (const status of ['owned', 'wanted', 'gone'] as const) {
      const menu = thingMenu(thing({ status }), true)
      const markAs = menu.find((option) => !('type' in option) && option.key === 'status')
      expect(
        markAs && 'children' in markAs ? markAs.children?.map((c) => 'key' in c && c.key) : null,
      ).toEqual(
        ['owned', 'wanted', 'gone'].filter((other) => other !== status).map((s) => `status:${s}`),
      )
    }
    // An editor in view mode: Add class waits for edit mode, as the page's
    // other class actions do.
    expect(keys(thingMenu(thing(), true))).toEqual([
      'move',
      'inside',
      'duplicate',
      'list',
      'status',
      'status:wanted',
      'status:gone',
      'export',
      'qr',
      'delete',
    ])
    expect(keys(thingMenu(thing(), true, true))).toContain('class')
  })

  it('offers a viewer only what changes nothing: the QR code and its label', () => {
    expect(keys(thingMenu(thing(), false))).toEqual(['qr'])
    expect(keys(thingMenu(thing(), false, true))).toEqual(['qr'])
  })

  it('offers labels for everything inside a Thing only while something is inside it', () => {
    const labels = (one: Thing, canEdit: boolean) =>
      thingMenu(one, canEdit).filter((option) => 'key' in option && option.key === 'labels')
    for (const canEdit of [true, false]) {
      expect(labels(thing(), canEdit)).toEqual([])
      // Inside a box inside it: everything inside, not only its own.
      expect(labels(thing({ children_count: 1, descendants_count: 4 }), canEdit)).toEqual([
        { key: 'labels', label: 'Labels for everything inside' },
      ])
    }
  })

  it('sets Delete apart from the rows above it', () => {
    const menu = thingMenu(thing(), true)
    const last = menu.at(-1)
    expect(last && 'key' in last && last.key).toBe('delete')
    expect(menu.at(-2)).toMatchObject({ type: 'divider' })
  })
})

describe('the place pickers', () => {
  it('label each place with its path, in the tree order', () => {
    const garage = { id: 'g', name: 'Garage', parent_id: null }
    const rack = { id: 'r', name: 'Rack', parent_id: 'g' }
    const shelf = { id: 's', name: 'Top shelf', parent_id: 'r' }
    expect(placePathOptions([garage, rack, shelf])).toEqual([
      { label: 'Garage', value: 'g' },
      { label: 'Garage › Rack', value: 'r' },
      { label: 'Garage › Rack › Top shelf', value: 's' },
    ])
  })
})
