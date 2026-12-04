// The Thing page in one column (a phone, a tablet) ends on History: Purchase &
// warranty, Notes & tags, Documents and Maintenance come before it, in the
// page's reading and focus order as well as on screen. On a phone the column
// used to read Details, Parts & slots, History, Purchase & warranty, so a
// Thing with a long history put what it cost and its warranty far down.
// On a desktop History stays the main column's last card, beside the side
// column. Measured in Chromium with the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const ID = '019f0000-0000-7000-8000-0000000000c1'
const base = {
  id: ID,
  parent_id: null,
  name: 'Network cabinet',
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Acme',
  model: 'R1',
  serial_number: null,
  purchased_at: '2025-03-01',
  price: '120.00',
  currency: 'EUR',
  vendor: 'Shop',
  warranty_until: '2027-03-01',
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
  photos_count: 0,
  documents_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
const event = (n: number) => ({
  id: `019f0000-0000-7000-8000-0000000004${String(n).padStart(2, '0')}`,
  thing_id: ID,
  kind: 'note',
  note: `Checked the fans (${n})`,
  data: {},
  actor: null,
  created_at: `2026-11-${String(10 + n).padStart(2, '0')}T10:00:00Z`,
})
const child = {
  ...base,
  id: '019f0000-0000-7000-8000-0000000000c2',
  parent_id: ID,
  name: 'Router',
  purchased_at: null,
  price: null,
  warranty_until: null,
  path: [{ id: ID, name: 'Network cabinet', is_place: true }],
}
const photo = {
  id: '019f0000-0000-7000-8000-000000000301',
  thing_id: ID,
  name: 'IMG_0.jpg',
  content_type: 'image/jpeg',
  size_bytes: 365_363,
  width: 1200,
  height: 800,
  is_cover: true,
  thumbnail_url: `/api/things/${ID}/photos/x/thumbnail`,
  original_url: `/api/things/${ID}/photos/x/original`,
  created_at: '2026-10-19T10:00:00Z',
}

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  purchases: vi.fn(async () => ({ items: [], stats: [] })),
  thingLists: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingView from '../../src/views/things/ThingView.vue'
import { inWorkspaceAs } from '../components/workspace-role'

inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

type Case = 'plain' | 'full'

async function open(width: number, kind: Case) {
  await page.viewport(width, 900)
  const full = kind === 'full'
  api.getThing.mockResolvedValue({
    ...base,
    is_place: full,
    notes: full ? 'Top shelf, behind the door.' : null,
    tags: full ? ['network'] : [],
    children_count: full ? 1 : 0,
    descendants_count: full ? 1 : 0,
    photos_count: full ? 1 : 0,
  })
  api.listThings.mockResolvedValue(full ? { ...empty, items: [child], total: 1 } : empty)
  api.thingEvents.mockResolvedValue({ ...empty, items: [1, 2, 3].map(event), total: 3 })
  api.photos.mockResolvedValue({ items: full ? [photo] : [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${ID}`)
  wrapper = mount(RouterView, {
    attachTo: document.body,
    global: { plugins: [router, createPinia()] },
  })
  await flushPromises()
  await new Promise((done) => setTimeout(done, 100))
  await flushPromises()
  expect(document.body.textContent).toContain('Network cabinet')
}

/** The layout's cell around `el`: the card a column (or the page's grid) holds. */
function cellOf(el: Element): HTMLElement {
  let node = el as HTMLElement
  for (;;) {
    const parent = node.parentElement
    if (!parent) throw new Error('not in the page grid')
    if (parent.matches('.t-stack, .t-cols') || getComputedStyle(parent).display === 'contents')
      return node
    node = parent
  }
}

/** The card whose heading reads `title`. */
function card(title: string): HTMLElement {
  const heading = [...document.querySelectorAll<HTMLElement>('h1, h2, h3, h4')].find(
    (h) => h.textContent?.trim() === title,
  )
  if (!heading) throw new Error(`no "${title}" heading`)
  return cellOf(heading)
}

/** The page's visible card headings in document (reading, Tab) order. */
function headings(): string[] {
  return [...document.querySelectorAll<HTMLElement>('.t-cols h2, .t-cols h3')]
    .filter((h) => h.getClientRects().length > 0)
    .map((h) => h.textContent?.trim() ?? '')
}

const rect = (el: Element) => el.getBoundingClientRect()

describe('the Thing page in one column', () => {
  for (const width of [390, 768]) {
    for (const kind of ['plain', 'full'] as const) {
      it(`ends on History at ${width} (${kind})`, async () => {
        await open(width, kind)
        const history = card('History')
        const purchase = card('Purchase & warranty')
        // On screen: History is the lowest card and starts below Purchase & warranty.
        const cards = [...document.querySelectorAll<HTMLElement>('.t-cols h2, .t-cols h3')]
          .filter((h) => h.getClientRects().length > 0)
          .map(cellOf)
        for (const other of cards) {
          if (other === history) continue
          expect(rect(other).bottom, other.textContent?.slice(0, 30)).toBeLessThanOrEqual(
            rect(history).top + 0.5,
          )
        }
        expect(rect(purchase).bottom).toBeLessThanOrEqual(rect(history).top)
        // One column: History as wide as Purchase & warranty, at the same left edge.
        expect(Math.round(rect(history).left)).toBe(Math.round(rect(purchase).left))
        expect(Math.round(rect(history).width)).toBe(Math.round(rect(purchase).width))
        // In reading order too, so Tab and a screen reader reach it last.
        const order = headings()
        expect(order.at(-1)).toBe('History')
        expect(order.indexOf('Purchase & warranty')).toBeLessThan(order.indexOf('History'))
        if (kind === 'full') {
          expect(order).toContain('Notes & tags')
          expect(order.indexOf('Notes & tags')).toBeLessThan(order.indexOf('History'))
          expect(order.indexOf('Inside')).toBeLessThan(order.indexOf('Purchase & warranty'))
        }
        // Its entries came with it.
        expect(history.textContent).toContain('Nov 13, 2026')
      })
    }
  }

  it('keeps History in the main column on a desktop (1280)', async () => {
    await open(1280, 'full')
    const history = card('History')
    const purchase = card('Purchase & warranty')
    const details = card('Details')
    expect(Math.round(rect(history).left)).toBe(Math.round(rect(details).left))
    expect(Math.round(rect(history).width)).toBe(Math.round(rect(details).width))
    expect(rect(history).right).toBeLessThan(rect(purchase).left)
    // The main column's last card: right under the one before it, not below the side column.
    const main = history.parentElement!
    expect(main.classList).toContain('t-cols__main')
    expect(main.lastElementChild).toBe(history)
  })

  it('moves History back and forth as the window crosses the desktop width', async () => {
    await open(1280, 'full')
    await page.viewport(390, 900)
    await expect.poll(() => headings().at(-1)).toBe('History')
    await page.viewport(1280, 900)
    await expect
      .poll(() => card('History').parentElement!.classList.contains('t-cols__main'))
      .toBe(true)
    const history = card('History')
    expect(history.textContent).toContain('Nov 13, 2026')
  })

  // A tablet turned across the desktop width (portrait 820, landscape 1180)
  // while something in History is in use: the card moves, the rest stays put.
  for (const [from, to] of [
    [390, 1280],
    [1280, 390],
  ] as const) {
    it(`keeps History's Log dialog modal and focused from ${from} to ${to}`, async () => {
      await open(from, 'full')
      const log = [...card('History').querySelectorAll('button')].find(
        (b) => b.textContent?.trim() === 'Log',
      )
      log!.click()
      await expect.poll(() => document.querySelector('dialog[open]')).toBeTruthy()
      const dialog = document.querySelector<HTMLDialogElement>('dialog[open]')!
      await expect.poll(() => dialog.contains(document.activeElement)).toBe(true)
      const inside = document.activeElement
      await page.viewport(to, 900)
      await expect
        .poll(() => card('History').parentElement!.classList.contains('t-cols__main'))
        .toBe(to === 1280)
      expect(dialog.open).toBe(true)
      // Still on the top layer: the page behind stays inert, Escape still cancels.
      expect(dialog.matches(':modal')).toBe(true)
      expect(document.activeElement).toBe(inside)
    })

    it(`keeps the focus on a History tab from ${from} to ${to}`, async () => {
      await open(from, 'full')
      const tab = [...card('History').querySelectorAll<HTMLElement>('[role="tab"]')].at(-1)!
      tab.focus()
      expect(document.activeElement).toBe(tab)
      await page.viewport(to, 900)
      await expect
        .poll(() => card('History').parentElement!.classList.contains('t-cols__main'))
        .toBe(to === 1280)
      await expect.poll(() => document.activeElement).toBe(tab)
    })
  }
})
