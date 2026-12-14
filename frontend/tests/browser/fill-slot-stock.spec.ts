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

function summary(
  id: string,
  name: string,
  quantity: number,
  inEva04: boolean,
  path: { id: string; name: string }[] = inEva04 ? [EVA04] : [],
) {
  return {
    id,
    parent_id: path.length ? path[path.length - 1].id : null,
    name,
    asset_id: null,
    asset_label: null,
    status: 'owned',
    quantity,
    manufacturer: 'Arctic',
    model: 'P12 Pro',
    tags: [],
    path,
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

const STOCK = [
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
]

async function open(width: number, accepted: unknown[] = STOCK) {
  await page.viewport(width, 844)
  api.slotCandidates.mockResolvedValue({
    accepts_classes: [FAN],
    inside: [],
    accepted,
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
    (meta) => meta.closest<HTMLElement>('.ik-row') as HTMLElement,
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

/** The vertical middle of an element, in CSS pixels. */
const middle = (el: Element) => {
  const r = el.getBoundingClientRect()
  return r.top + r.height / 2
}

// The chip says what picking the row does, so it stands with the row's check
// at its end, on the check's middle: not down on the meta line under the name.
describe.each([390, 1280])('the chip at %i', (width) => {
  it.each([
    ['takes one', 0],
    ['will move', 1],
  ])('"%s" is centred on the row\'s check', async (_word, index) => {
    const { rows } = await open(width)
    const row = rows[index]
    const chip = row.querySelector<HTMLElement>('.ik-chip')!
    const check = row.querySelector<HTMLElement>('.ik-row__check')!
    expect(Math.abs(middle(chip) - middle(check))).toBeLessThanOrEqual(1)
    // Before the check, on its line, and clear of the name and the meta line.
    expect(chip.getBoundingClientRect().right).toBeLessThanOrEqual(
      check.getBoundingClientRect().left,
    )
    const meta = row.querySelector<HTMLElement>('.t-meta')!
    expect(meta.contains(chip)).toBe(false)
    expect(meta.getBoundingClientRect().right).toBeLessThanOrEqual(
      chip.getBoundingClientRect().left,
    )
  })
})

// On a phone the chip has its own column at the row's end. The name and the
// meta line take the rest: a name like the fans' still shows whole beside
// the chip, a longer one is cut with "…" short of it, and the meta line
// ("×14 · in … · slot") is cut inside the same room, the count kept whole.
describe.each([360, 390])('a long row at %i', (width) => {
  const deep = [
    { id: '019f0000-0000-7000-8000-0000000000b1', name: 'Server room, rack two' },
    { id: '019f0000-0000-7000-8000-0000000000b2', name: 'Upper shelf' },
    EVA04,
  ]
  const LONG = [
    {
      thing: summary('019f0000-0000-7000-8000-000000000003', 'Arctic P12 Pro PST', 14, true, deep),
      will_move: false,
      slot_name: 'Front intake fans, left bank',
    },
    {
      thing: summary(
        '019f0000-0000-7000-8000-000000000004',
        'Noctua NF-A12x25 PWM chromax.black.swap, the quiet ones from the old build',
        1,
        true,
        deep,
      ),
      will_move: true,
      slot_name: 'Front intake fans, left bank',
    },
  ]

  it('keeps the name and the meta line in their room, cut with "…"', async () => {
    const { rows } = await open(width, LONG)
    for (const row of rows) {
      const chip = row.querySelector<HTMLElement>('.ik-chip')!
      const name = row.querySelector<HTMLElement>('.t-strong')!
      const meta = row.querySelector<HTMLElement>('.t-meta')!
      const slot = row.querySelector<HTMLElement>('.f-cand__slot')!
      const chipLeft = chip.getBoundingClientRect().left
      // The chip whole, on one line.
      expect(chip.scrollWidth).toBeLessThanOrEqual(chip.clientWidth + 1)
      expect(chip.getBoundingClientRect().height).toBeLessThan(24)
      // Name and meta line end before the chip, and nothing in the meta
      // line spills out of it.
      for (const line of [name, meta]) {
        expect(line.getBoundingClientRect().right, line.className).toBeLessThanOrEqual(chipLeft)
      }
      expect(meta.scrollWidth, 'meta line').toBeLessThanOrEqual(meta.clientWidth + 1)
      for (const part of meta.children) {
        expect(part.getBoundingClientRect().right, part.textContent ?? '').toBeLessThanOrEqual(
          meta.getBoundingClientRect().right + 0.5,
        )
      }
      // The slot's name is what gives way, cut with "…".
      expect(slot.scrollWidth).toBeGreaterThan(slot.clientWidth)
      expect(getComputedStyle(slot).textOverflow).toBe('ellipsis')
    }
    const [pack, long] = rows
    // The fans' name is short enough to show whole beside "takes one".
    const packName = pack.querySelector<HTMLElement>('.t-strong')!
    expect(packName.scrollWidth).toBeLessThanOrEqual(packName.clientWidth)
    shownWhole(pack, '×14')
    // The long one is cut, and still has most of the row.
    const longName = long.querySelector<HTMLElement>('.t-strong')!
    expect(longName.scrollWidth).toBeGreaterThan(longName.clientWidth)
    expect(getComputedStyle(longName).textOverflow).toBe('ellipsis')
    expect(longName.clientWidth).toBeGreaterThan(long.getBoundingClientRect().width / 2 - 40)
  })
})
