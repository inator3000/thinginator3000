// The Fill sheet tells a pack from single Things, at 390 and 1280 in Chromium
// with the kit's and the app's styles: the pack's row shows how many ("×14")
// and a "takes one" chip, read to a screen reader as "One of 14 goes into
// Fans", not "will move"; a single fan in another server's slot keeps "will
// move" and says which slot it is in: "in EVA-04 · Fans". The rows come in
// the order the server sends them (the stock first is the API's).
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'

const api = vi.hoisted(() => ({ slotCandidates: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { Thing } from '../../src/api/contracts'
import FillSlotModal from '../../src/components/FillSlotModal.vue'

const FAN = { id: '019f0000-0000-7000-8000-0000000000c1', name: 'Fan' }
const FANS = '019f0000-0000-7000-8000-0000000000d3'
const EVA04 = { id: '019f0000-0000-7000-8000-0000000000a4', name: 'EVA-04' }

function summary(id: string, name: string, quantity: number, inEva04: boolean) {
  return {
    id,
    parent_id: inEva04 ? EVA04.id : null,
    name,
    asset_id: null,
    asset_label: null,
    status: 'owned',
    quantity,
    manufacturer: 'Arctic',
    model: 'P12 Pro',
    tags: [],
    path: inEva04 ? [EVA04] : [],
    children_count: 0,
    slot_field_id: inEva04 ? FANS : null,
    classes: [FAN],
    missing_required: [],
    hidden_fields: [],
    cover: null,
  }
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(width: number) {
  await page.viewport(width, 844)
  api.slotCandidates.mockResolvedValue({
    accepts_classes: [FAN],
    inside: [],
    accepted: [
      {
        thing: summary('019f0000-0000-7000-8000-000000000001', 'Arctic P12 Pro PST', 14, false),
        will_move: false,
        slot_name: null,
      },
      {
        thing: summary('019f0000-0000-7000-8000-000000000002', 'Arctic P12 Pro', 1, true),
        will_move: true,
        slot_name: 'Fans',
      },
    ],
    others: [],
  })
  wrapper = mount(FillSlotModal, {
    props: {
      show: false,
      thing: { id: '019f0000-0000-7000-8000-0000000000a7', name: 'EVA-07' } as Thing,
      field: {
        id: FANS,
        name: 'Fans',
        slot: { accepts_classes: [FAN], max: 6, count: 2 },
      } as never,
      className: 'Server',
    },
    attachTo: document.body,
    global: { plugins: [createPinia()] },
  })
  // The sheet looks the Things up as it opens.
  await wrapper.setProps({ show: true })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 400))
  const dialog = document.querySelector<HTMLElement>('dialog[open]')
  if (!dialog) throw new Error('no dialog')
  const rows = [...dialog.querySelectorAll<HTMLElement>('[data-group="accepted"] .t-meta')].map(
    (meta) => meta.parentElement as HTMLElement,
  )
  return { dialog, rows }
}

/** The element whose own text is `text`, shown whole inside `row`. */
function shownWhole(row: HTMLElement, text: string): DOMRect {
  const one = [...row.querySelectorAll<HTMLElement>('*')].find(
    (el) =>
      el.textContent?.trim() === text &&
      ![...el.children].some((c) => c.textContent?.trim() === text),
  )
  if (!one) throw new Error(`no "${text}" in ${row.textContent}`)
  const rect = one.getBoundingClientRect()
  const frame = row.getBoundingClientRect()
  expect(rect.width, `"${text}" has a width`).toBeGreaterThan(4)
  expect(one.scrollWidth, `"${text}" is not cut`).toBeLessThanOrEqual(one.clientWidth + 1)
  expect(rect.left).toBeGreaterThanOrEqual(frame.left)
  expect(rect.right).toBeLessThanOrEqual(frame.right + 0.5)
  return rect
}

describe.each([390, 1280])('at %i', (width) => {
  it('the pack shows ×14 and "takes one", read as one of 14 going into Fans', async () => {
    const { rows } = await open(width)
    const [pack, single] = rows
    expect(pack.textContent).toContain('Arctic P12 Pro PST')
    expect(single.textContent).toContain('Arctic P12 Pro')
    shownWhole(pack, '×14')
    shownWhole(pack, 'takes one')
    expect(pack.textContent).not.toContain('will move')
    const chip = pack.querySelector<HTMLElement>('.ik-chip')!
    // Seen as "takes one", heard as what happens.
    expect(chip.querySelector('[aria-hidden="true"]')?.textContent?.trim()).toBe('takes one')
    const spoken = [...chip.querySelectorAll<HTMLElement>('span')].find(
      (el) => el.textContent?.trim() === 'One of 14 goes into Fans',
    )
    expect(spoken).toBeTruthy()
    expect(spoken!.getBoundingClientRect().width).toBeLessThanOrEqual(1)
  })

  it('a single fan in another slot keeps "will move" and no count, and says "in EVA-04 · Fans"', async () => {
    const { rows } = await open(width)
    const single = rows[1]
    shownWhole(single, 'will move')
    expect(single.textContent).not.toContain('×')
    expect(single.textContent).not.toContain('takes one')
    const path = single.querySelector<HTMLElement>('.t-path')!
    expect(path.textContent?.replace(/\s+/g, ' ').trim()).toBe('in EVA-04')
    const slot = shownWhole(single, '· Fans')
    // On the same line, right after the path.
    const at = path.getBoundingClientRect()
    expect(Math.abs(slot.top - at.top)).toBeLessThan(4)
    expect(slot.left - at.right).toBeGreaterThanOrEqual(0)
    expect(slot.left - at.right).toBeLessThan(12)
  })

  it('"takes one" is in a tone of its own, not the amber of "will move"', async () => {
    const { rows } = await open(width)
    const [pack, single] = rows
    const takesOne = pack.querySelector<HTMLElement>('.ik-chip')!
    const willMove = single.querySelector<HTMLElement>('.ik-chip')!
    const tone = (chip: HTMLElement) =>
      [...chip.classList].find((c) => /^ik-chip--(?!compact)/.test(c))
    expect(tone(willMove)).toBe('ik-chip--warning')
    expect(tone(takesOne)).toBeTruthy()
    expect(tone(takesOne)).not.toBe(tone(willMove))
    // The tone's token resolves to another colour in this theme too.
    const ink = (chip: HTMLElement) =>
      getComputedStyle(chip).getPropertyValue('--ik-chip-tone').trim()
    expect(ink(takesOne)).not.toBe('')
    expect(ink(takesOne)).not.toBe(ink(willMove))
  })
})
