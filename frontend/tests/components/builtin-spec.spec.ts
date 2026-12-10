// The built-in fields as one spec (`api/generated/builtin-fields.json`, written
// from the server's `builtin_fields.py`): the search reads every alias a field
// declares as its key, the table's columns stand in the spec's order, and the
// built-in class editor puts built-in and custom fields in one order that it
// saves with the class.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import spec from '../../src/api/generated/builtin-fields.json'
import { keysAbout, querySorts, suggestions } from '../../src/lib/thingQuery'
import { pickerOptions } from '../../src/lib/thingTable'

describe('the search', () => {
  it('reads each alias a built-in field declares as its key', () => {
    const fields = spec.blocks.flatMap((block) => block.fields)
    expect(fields.some((field) => field.aliases.length)).toBe(true)
    for (const field of fields) {
      for (const alias of field.aliases) {
        expect([...keysAbout(`${alias}:x`)]).toEqual([...keysAbout(`${field.key}:x`)])
      }
    }
    expect([...keysAbout('serial_number:x')]).toEqual([...keysAbout('serial:x')])
    expect([...keysAbout('vendor:ikea')]).toEqual([...keysAbout('shop:ikea')])
    expect([...keysAbout('details.serial_number:x')]).toEqual([...keysAbout('serial:x')])
  })

  it('sorts by an alias as by its key', () => {
    expect(querySorts('sort:vendor').map((sort) => sort.key)).toEqual(['shop'])
    expect(querySorts('sort:serial_number:desc').map((sort) => sort.key)).toEqual(['serial'])
  })

  it('suggests the key, not its aliases', () => {
    const vocabulary = { classes: [], tags: [], places: [] }
    const offered = (text: string) =>
      suggestions(text, text.length, vocabulary).map((one) => one.label)
    expect(offered('ser')).toContain('serial:')
    expect(offered('ser')).not.toContain('serial_number:')
    expect(offered('ven')).not.toContain('vendor:')
  })
})

describe('the Things table', () => {
  it("offers the built-in fields' columns in the spec's order", () => {
    const keys = pickerOptions(new Map(), []).map((option) => option.key)
    expect(keys).toEqual([
      'name',
      'class',
      'place',
      'status',
      'quantity',
      'maker',
      'model',
      'serial',
      'bought',
      'warranty',
      'price',
      // Price's subtree total stands beside it (not a field of its own).
      'sum(price)',
      'added',
      'changed',
    ])
    // A field the workspace hides takes its column out.
    expect(pickerOptions(new Map(), ['serial_number']).map((option) => option.key)).not.toContain(
      'serial',
    )
  })
})

const details = {
  key: 'details',
  name: 'Details',
  things_count: 3,
  updated_at: null,
  fields: [
    { key: 'quantity', name: 'Quantity', type: 'number', hideable: false, hidden: false },
    { key: 'manufacturer', name: 'Manufacturer', type: 'text', hideable: true, hidden: false },
    { key: 'model', name: 'Model', type: 'text', hideable: true, hidden: false },
    { key: 'serial_number', name: 'Serial number', type: 'text', hideable: true, hidden: true },
  ].map((field) => ({ ...field, query_key: field.key, aliases: [] })),
  custom_fields: [
    {
      id: 'f-firmware',
      name: 'Firmware',
      type: 'text',
      unit: null,
      required: false,
      min: 0,
      max: null,
      accepts_classes: [],
      values_count: 0,
      slotted_count: 0,
    },
  ],
  order: ['quantity', 'manufacturer', 'f-firmware', 'model', 'serial_number'],
}

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the custom classes' fields.
  classes: vi.fn(async () => ({ items: [] as unknown[] })),
  builtinClasses: vi.fn(),
  updateBuiltinClass: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import BuiltinClassView from '../../src/views/classes/BuiltinClassView.vue'
import { inWorkspaceAs } from './workspace-role'

inWorkspaceAs('owner')

describe('the built-in class editor', () => {
  let wrapper: ReturnType<typeof mount> | undefined

  beforeEach(() => vi.clearAllMocks())
  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    document.body.innerHTML = ''
  })

  async function open() {
    api.builtinClasses.mockResolvedValue({ items: [details] })
    api.updateBuiltinClass.mockImplementation(async (_key: string, body: { order: unknown[] }) => ({
      ...details,
      updated_at: '2026-11-25T07:00:00Z',
      order: body.order.map((entry) => (typeof entry === 'number' ? 'f-firmware' : entry)),
    }))
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/classes/built-in/:block', component: BuiltinClassView },
        { path: '/:rest(.*)*', component: { template: '<p />' } },
      ],
    })
    await router.push('/classes/built-in/details')
    wrapper = mount(
      { template: '<router-view />' },
      { attachTo: document.body, global: { plugins: [router, createPinia()] } },
    )
    await flushPromises()
  }

  const order = () =>
    [...document.body.querySelectorAll('[data-order-row] .t-strong')].map((node) =>
      node.textContent?.trim(),
    )

  async function choose(menu: string, label: string) {
    const trigger = document.body.querySelector<HTMLElement>(`[aria-label="${menu}"]`)
    trigger?.click()
    await flushPromises()
    const list = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    const item = [...(list?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find(
      (option) => option.textContent?.trim() === label,
    )
    if (!item) throw new Error(`no ${label}`)
    item.click()
    await flushPromises()
  }

  it('lists built-in and custom fields in one order, and saves a move with the class', async () => {
    await open()
    expect(order()).toEqual(['Quantity', 'Manufacturer', 'Firmware', 'Model', 'Serial number'])
    // A hidden field keeps its place, marked.
    expect(document.body.querySelector('[data-order-row]:last-child')?.textContent).toContain(
      'hidden',
    )

    await choose('Quantity: move', 'Move down')
    expect(order()).toEqual(['Manufacturer', 'Quantity', 'Firmware', 'Model', 'Serial number'])
    await choose('Firmware: move', 'Move up')
    expect(order()).toEqual(['Manufacturer', 'Firmware', 'Quantity', 'Model', 'Serial number'])

    const save = [...document.body.querySelectorAll('button')].find(
      (button) => button.textContent?.trim() === 'Save changes',
    )
    save?.click()
    await flushPromises()
    expect(api.updateBuiltinClass).toHaveBeenCalledTimes(1)
    const [, body] = api.updateBuiltinClass.mock.calls[0] as [string, Record<string, unknown>]
    // Built-in fields by column, custom ones by their index in `fields`.
    expect(body.order).toEqual(['manufacturer', 0, 'quantity', 'model', 'serial_number'])
    expect(body.fields).toEqual([
      {
        id: 'f-firmware',
        name: 'Firmware',
        type: 'text',
        unit: null,
        required: false,
        default: null,
        follows: null,
      },
    ])
  })

  it('orders the fields in the Order card alone: Custom fields offers no move', async () => {
    await open()
    const custom = [...document.body.querySelectorAll<HTMLElement>('.ik-card')].find((card) =>
      card.querySelector('.ik-card__header')?.textContent?.includes('Custom fields'),
    )
    expect(custom?.querySelector('[data-field-row]')).not.toBeNull()
    // No handle to drag.
    expect(custom?.querySelector('[aria-roledescription="drag handle"]')).toBeNull()
    // The field's ⋮ sets its source, duplicates and deletes, and moves nothing.
    const trigger = custom?.querySelector<HTMLElement>('[aria-label="Field actions"]')
    trigger?.click()
    await flushPromises()
    const labels = [
      ...(document
        .getElementById(trigger?.getAttribute('aria-controls') ?? '')
        ?.querySelectorAll('[role="menuitem"]') ?? []),
    ].map((item) => item.textContent?.trim())
    expect(labels).toEqual(['Copy or follow…', 'Duplicate field', 'Delete field'])
  })

  it('moves a field with Alt+↑ / Alt+↓ from anywhere in its Order row', async () => {
    await open()
    const trigger = document.body.querySelector<HTMLElement>('[aria-label="Manufacturer: move"]')
    trigger?.focus()
    trigger?.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'ArrowDown', altKey: true, bubbles: true }),
    )
    await flushPromises()
    expect(order()).toEqual(['Quantity', 'Firmware', 'Manufacturer', 'Model', 'Serial number'])
    const handle = document.body.querySelector<HTMLElement>('[aria-label="Move Manufacturer"]')
    handle?.focus()
    for (const _ of [1, 2]) {
      handle?.dispatchEvent(
        new KeyboardEvent('keydown', { key: 'ArrowUp', altKey: true, bubbles: true }),
      )
      await flushPromises()
    }
    expect(order()).toEqual(['Manufacturer', 'Quantity', 'Firmware', 'Model', 'Serial number'])
    // Without Alt the ⋮ keeps its own keys: nothing moves.
    document.body
      .querySelector<HTMLElement>('[aria-label="Model: move"]')
      ?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true }))
    await flushPromises()
    expect(order()).toEqual(['Manufacturer', 'Quantity', 'Firmware', 'Model', 'Serial number'])
  })
})
