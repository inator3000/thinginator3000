// Edit N things as it is painted, on a phone and on a desktop: the dialog
// never scrolls sideways, each field's Set / Clear stand on its row beside
// its name, a value typed after Set takes the row's width, and the preview's
// was → will be lines wrap inside the dialog.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import '../../src/styles/modals.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h, ref } from 'vue'

const LONG = 'A very long manufacturer name that goes on and on past the width of a phone'
const SUMMARY = {
  fields: [
    { key: 'name', label: 'Name', value: null, mixed: true },
    { key: 'status', label: 'Status', value: 'owned', mixed: false },
    { key: 'notes', label: 'Notes', value: null, mixed: false },
    { key: 'quantity', label: 'Quantity', value: '1', mixed: false },
    { key: 'manufacturer', label: 'Manufacturer', value: LONG, mixed: false },
    { key: 'model', label: 'Model', value: null, mixed: true },
    { key: 'serial_number', label: 'Serial number', value: null, mixed: false },
    { key: 'purchased_at', label: 'Bought on', value: null, mixed: false },
    { key: 'price', label: 'Price', value: null, mixed: true },
    { key: 'currency', label: 'Currency', value: 'EUR', mixed: false },
    { key: 'vendor', label: 'Shop', value: null, mixed: false },
    { key: 'link', label: 'Link', value: null, mixed: false },
    { key: 'warranty_until', label: 'Warranty until', value: null, mixed: false },
  ],
  tags: [
    { name: 'tools', count: 12 },
    { name: 'garage', count: 3 },
    { name: 'red', count: 1 },
  ],
  classes: [
    {
      id: '019f0000-0000-7000-8000-00000000c1a5',
      name: 'Server',
      fields: [
        {
          id: '019f0000-0000-7000-8000-00000000a0a0',
          name: 'RAM',
          type: 'number',
          unit: 'GB',
          value: null,
          mixed: true,
        },
      ],
    },
  ],
}
const PREVIEW = {
  count: 12,
  changing: 12,
  unchanged: 0,
  rows: Array.from({ length: 12 }, (_, n) => ({
    id: `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`,
    name: `Cable ${n + 1}`,
    asset_label: n % 2 ? `000-0${10 + n}` : null,
    changes: [
      { key: 'manufacturer', label: 'Manufacturer', was: LONG, will_be: 'Makita' },
      { key: 'tags', label: 'Tags', was: 'garage, red, tools', will_be: 'garage, shed, tools' },
    ],
  })),
  more_rows: 0,
  conflicts: [],
  more_conflicts: 0,
  summary: null,
  edit_id: null,
}

const api = vi.hoisted(() => ({ bulkEditThings: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import BulkEditModal from '../../src/components/BulkEditModal.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

// The kit's dialog grows in from half its size, so a box read while it
// grows is scaled with it (a 4px gap read as 3px): wait until nothing on
// the page moves any more. Reading the animations starts any transition
// the last change asked for; one that never ends (a spinner) is left alone.
async function still() {
  const moving = document
    .getAnimations()
    .filter((animation) => animation.effect?.getComputedTiming().endTime !== Infinity)
  await Promise.all(moving.map((animation) => animation.finished.catch(() => undefined)))
}
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 250))
  await flushPromises()
  await still()
}
const dialog = () => document.querySelector<HTMLElement>('dialog[open]')
const button = (label: string) =>
  [...(dialog()?.querySelectorAll<HTMLButtonElement>('button') ?? [])].find(
    (one) => one.getAttribute('aria-label') === label || one.textContent?.trim() === label,
  )
const fieldRow = (label: string) =>
  [...(dialog()?.querySelectorAll<HTMLElement>('.t-bulk-edit__field') ?? [])].find(
    (one) => one.querySelector('.t-bulk-edit__label')?.textContent?.trim() === label,
  )
// Nothing in the dialog is wider than the dialog.
function noSideways() {
  for (const scroller of dialog()?.querySelectorAll<HTMLElement>('*') ?? []) {
    const style = getComputedStyle(scroller)
    if (!/(auto|scroll)/.test(style.overflowX + style.overflow)) continue
    expect(scroller.scrollWidth, scroller.className).toBeLessThanOrEqual(scroller.clientWidth + 1)
  }
  const box = dialog()?.getBoundingClientRect()
  expect(box && box.right).toBeLessThanOrEqual(window.innerWidth + 0.5)
}

async function open() {
  api.bulkEditThings.mockImplementation(async (body: { edit?: object }) =>
    body.edit ? PREVIEW : { ...PREVIEW, rows: [], changing: 0, summary: SUMMARY },
  )
  const show = ref(true)
  wrapper = mount(
    {
      render: () =>
        h(BulkEditModal, {
          show: show.value,
          'onUpdate:show': (value: boolean) => {
            show.value = value
          },
          count: 12,
          ids: PREVIEW.rows.map((one) => one.id),
        }),
    },
    { attachTo: document.body },
  )
  await settle()
}

describe.each([
  ['phone', 390, 760],
  ['desktop', 800, 600],
])('Edit N things on a %s', (_name, width, height) => {
  it('stands inside the screen, each field with its Set and Clear beside its name', async () => {
    await page.viewport(width, height)
    await open()
    expect(dialog()?.querySelector('h2')?.textContent).toBe('Edit 12 things')
    noSideways()
    const row = fieldRow('Manufacturer')
    const name = row?.querySelector('.t-bulk-edit__label')?.getBoundingClientRect()
    const set = button('Set Manufacturer')?.getBoundingClientRect()
    const clear = button('Clear Manufacturer')?.getBoundingClientRect()
    expect(name && set && clear).toBeTruthy()
    if (!name || !set || !clear) return
    // The buttons sit on the row, beside the words (its name and its state), not under them.
    const state = row?.querySelector('.t-bulk-edit__state')?.getBoundingClientRect()
    expect(set.left).toBeGreaterThanOrEqual(name.right)
    expect(Math.abs(set.top - clear.top)).toBeLessThan(2)
    expect(set.top).toBeLessThan(state?.bottom ?? 0)
    // The name over its state, each on its own line, a few px apart.
    expect(state).toBeTruthy()
    if (state) {
      expect(state.top - name.bottom).toBeGreaterThanOrEqual(3.5)
      expect(state.top - name.bottom).toBeLessThan(8)
      expect(Math.abs(state.left - name.left)).toBeLessThan(1)
    }

    button('Set Manufacturer')?.click()
    await settle()
    const input = fieldRow('Manufacturer')?.querySelector('input')?.getBoundingClientRect()
    const box = fieldRow('Manufacturer')?.getBoundingClientRect()
    expect(input && box).toBeTruthy()
    if (input && box) expect(input.width).toBeGreaterThan(box.width * 0.5)
    // The box under the state line, not beside it.
    const under = fieldRow('Manufacturer')
      ?.querySelector('.t-bulk-edit__state')
      ?.getBoundingClientRect()
    if (input && under) expect(input.top).toBeGreaterThanOrEqual(under.bottom)
    noSideways()
  })

  it("says a quantity it cannot take in the error colour, not as the field's state", async () => {
    await page.viewport(width, height)
    await open()
    button('Set Quantity')?.click()
    await settle()
    const input = fieldRow('Quantity')?.querySelector('input')
    if (input) {
      input.value = 'two'
      input.dispatchEvent(new Event('input', { bubbles: true }))
    }
    await settle()
    const reason = document.getElementById(input?.getAttribute('aria-describedby') ?? '')
    // Neither the colour of the field's name nor of its state line.
    const name = fieldRow('Quantity')?.querySelector('.t-bulk-edit__label')
    const state = fieldRow('Quantity')?.querySelector('.t-bulk-edit__state')
    expect(reason && name && state).toBeTruthy()
    if (!reason || !name || !state) return
    const colour = getComputedStyle(reason).color
    expect(colour).not.toBe(getComputedStyle(name).color)
    expect(colour).not.toBe(getComputedStyle(state).color)
    expect(colour).not.toBe(getComputedStyle(dialog() ?? document.body).color)
  })

  it('previews was → will be inside the dialog', async () => {
    await page.viewport(width, height)
    await open()
    button('Set Model')?.click()
    await settle()
    const input = fieldRow('Model')?.querySelector('input')
    if (input) {
      input.value = 'S2'
      input.dispatchEvent(new Event('input', { bubbles: true }))
    }
    await settle()
    button('Preview')?.click()
    await settle()
    expect(dialog()?.textContent).toContain('Makita')
    const change = dialog()
      ?.querySelector<HTMLElement>('.t-bulk-edit__change')
      ?.getBoundingClientRect()
    const box = dialog()?.getBoundingClientRect()
    expect(change && box).toBeTruthy()
    if (change && box) expect(change.right).toBeLessThanOrEqual(box.right)
    noSideways()
    expect(button('Apply to 12')).toBeTruthy()
  })
})
