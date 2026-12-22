// Names on a phone, where a row has little room: a list's table shows as much
// of a name as the Things table does, and the picker of a place, where a press
// puts the Thing there, shows each name whole however deep it lies. The photo
// formats taken are readable beside the camera button, and a document's file
// name goes on more lines. In Chromium, for the widths.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h, type VNode } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({ placeTree: vi.fn(), photos: vi.fn(), documents: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { ThingListItem } from '../../src/api/contracts'
import PlacePicker from '../../src/components/PlacePicker.vue'
import ThingDocuments from '../../src/components/ThingDocuments.vue'
import ThingFormPhotos from '../../src/components/ThingFormPhotos.vue'
import ThingsTable from '../../src/components/ThingsTable.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function show(width: number, render: () => VNode) {
  await page.viewport(390, 844)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  const host = document.createElement('div')
  host.style.width = `${width}px`
  document.body.append(host)
  wrapper = mount({ render }, { global: { plugins: [router] }, attachTo: host })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 100))
}

const LONG = 'A thing with a long but ordinary name made of many short words'
const thing = {
  id: '019f0000-0000-7000-8000-000000000001',
  name: LONG,
  status: 'owned',
  quantity: 1,
  tags: [],
  path: [],
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  fields: {},
} as unknown as ThingListItem

it("a list's table gives a name the width the Things table does", async () => {
  const table = (extra: Record<string, unknown>) => () =>
    h(ThingsTable, {
      items: [thing],
      options: [],
      fields: new Map(),
      sort: { key: 'name', direction: 'asc' },
      columns: ['name', 'class', 'place', 'status', 'quantity'],
      pins: [],
      ...extra,
    })
  const nameWidth = () =>
    document.querySelector('.t-table__name-text')?.getBoundingClientRect().width ?? 0

  await show(332, table({}))
  const things = nameWidth()
  wrapper?.unmount()
  document.body.innerHTML = ''
  await show(332, table({ order: new Map([[thing.id, 1]]) }))

  expect(things).toBeGreaterThan(120)
  expect(nameWidth()).toBeCloseTo(things, 0)
})

it('the picker of a place cuts no name, nine levels deep', async () => {
  type Node = { id: string; name: string; children: Node[] }
  const levels = Array.from({ length: 9 }, (_, at) => ({
    id: `p${at}`,
    name: `Level ${at + 1} box with a middling name`,
    parent_id: at ? `p${at - 1}` : null,
    children_count: 1,
    cover: null,
    status: 'owned',
  }))
  api.placeTree.mockResolvedValue({ items: levels as unknown as Node[] })
  await show(330, () => h(PlacePicker, { open: true, current: null }))

  const names = [...document.querySelectorAll<HTMLElement>('.ik-row .t-strong')].slice(1)
  expect(names).toHaveLength(9)
  for (const name of names) {
    expect(name.scrollWidth, name.textContent ?? '').toBeLessThanOrEqual(name.clientWidth + 1)
    // Room for more than a letter or two on each line.
    expect(name.clientWidth, name.textContent ?? '').toBeGreaterThan(100)
  }
})

const cut = (one: HTMLElement) => one.scrollWidth > one.clientWidth + 1
/** The innermost elements that say `text`. */
const saying = (text: string) =>
  [...document.querySelectorAll<HTMLElement>('body *')].filter(
    (one) => !one.children.length && one.textContent?.trim() === text,
  )

it("the form's photo formats are not cut beside the camera", async () => {
  const photo = {
    id: 'ph1',
    name: 'wide.jpg',
    content_type: 'image/jpeg',
    size_bytes: 33_200,
    width: 40,
    height: 40,
    url: '/x',
    thumbnail_url: '/x',
  }
  api.photos.mockResolvedValue({ items: [photo], limit: 20 })
  await show(330, () =>
    h(ThingFormPhotos, {
      thingId: thing.id,
      thingName: 'Lamp',
      files: [],
      removed: [],
      order: [],
    }),
  )
  const formats = saying('JPEG, PNG, WebP or AVIF')
  expect(formats).toHaveLength(1)
  expect(formats.some(cut)).toBe(false)
})

it("a document's file name is not cut", async () => {
  const name = 'receipt-2025-10-20-amazon-order-306-1234567.pdf'
  const document = {
    id: 'd1',
    name,
    kind: 'receipt',
    content_type: 'application/pdf',
    size_bytes: 192,
    created_at: '2026-10-01T10:00:00Z',
    download_url: '/x',
  }
  api.documents.mockResolvedValue({ items: [document], limit: 20 })
  await show(330, () => h(ThingDocuments, { thingId: thing.id }))
  const [shown] = saying(name)
  expect(shown && cut(shown)).toBe(false)
  expect(shown?.scrollHeight).toBeLessThanOrEqual((shown?.clientHeight ?? 0) + 1)
})
