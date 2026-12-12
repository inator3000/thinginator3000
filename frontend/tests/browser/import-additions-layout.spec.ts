// Import → Thinginator export, in Chromium: what each class and field it
// would add carries is whole on a phone, the choice under it at its start;
// on a desktop the choice stands beside it.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/modals.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import type { ImportAddition } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  imports: vi.fn(),
  importStatus: vi.fn(),
  uploadHomeboxExport: vi.fn(),
  uploadThinginatorExport: vi.fn(),
  startImport: vi.fn(),
  deleteImport: vi.fn(),
  tags: vi.fn(),
  settings: vi.fn(),
  placeTree: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ImportModal from '../../src/components/ImportModal.vue'
import { job } from '../components/import-job'

function row(overrides: Partial<ImportAddition>): ImportAddition {
  return {
    kind: 'field',
    ref: 'f',
    class_name: 'Server',
    field_name: null,
    builtin: false,
    can_add: true,
    why: null,
    values: 0,
    things: 0,
    fields: 0,
    accepts: [],
    ...overrides,
  }
}

const ADDITIONS: ImportAddition[] = [
  row({ ref: 'f-rack', field_name: 'Rack unit', values: 2, things: 2 }),
  row({ ref: 'f-ram', field_name: 'RAM', can_add: false, why: 'type', values: 1, things: 1 }),
  row({ kind: 'class', ref: 'c-cable', class_name: 'Cable', values: 3, things: 2, fields: 1 }),
  row({
    kind: 'class',
    ref: 'c-patch',
    class_name: 'Patch panel',
    fields: 1,
    accepts: ['c-cable'],
  }),
  row({
    ref: 'f-firmware',
    class_name: 'Details',
    field_name: 'Firmware version of the management controller',
    builtin: true,
    values: 1,
    things: 1,
  }),
]

let wrapper: ReturnType<typeof mount> | undefined

async function open(width: number, height: number) {
  setActivePinia(createPinia())
  api.tags.mockResolvedValue([])
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.placeTree.mockResolvedValue({ items: [] })
  const base = job()
  api.imports.mockResolvedValue({
    items: [
      job({
        preview: {
          ...base.preview,
          classes: [
            { exported_name: 'server', name: 'Server', matched: true },
            { exported_name: 'Cable', name: 'Cable', matched: false },
            { exported_name: 'Patch panel', name: 'Patch panel', matched: false },
          ],
          additions: ADDITIONS,
          extras_name: 'Imported extras',
          extras_fields_max: 64,
        },
      }),
    ],
  })
  await page.viewport(width, height)
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ImportModal, { props: { show: true }, attachTo: host })
  for (let round = 0; round < 4; round++) {
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 100))
  }
}

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

// Each row of what it adds: its texts (the name, what it carries) and its choice.
function rows() {
  const section = document.querySelector('[aria-label="What it adds"]')
  const pickers = [
    ...(section?.querySelectorAll<HTMLElement>('[aria-label$=": what to do"]') ?? []),
  ]
  expect(pickers).toHaveLength(ADDITIONS.length)
  return pickers.map((picker) => {
    const row = picker.closest<HTMLElement>('.ik-row')!
    const texts = [...row.querySelectorAll<HTMLElement>('.t-strong, .t-meta')]
    return { picker: picker.getBoundingClientRect(), texts }
  })
}

const whole = (element: HTMLElement) => element.scrollWidth <= element.clientWidth + 1

it('on a phone, says whole what each row carries, its choice under it', async () => {
  await open(412, 915)
  for (const { picker, texts } of rows()) {
    for (const text of texts) {
      expect(whole(text), text.textContent ?? '').toBe(true)
      expect(picker.top, text.textContent ?? '').toBeGreaterThanOrEqual(
        text.getBoundingClientRect().bottom - 1,
      )
    }
  }
  // The long built-in field's name is there whole, on more than one line.
  const long = rows().at(-1)!.texts[0]!
  expect(long.textContent).toBe('Details · Firmware version of the management controller')
})

it('on a desktop, puts each choice beside what its row says', async () => {
  await open(1280, 900)
  for (const { picker, texts } of rows()) {
    const title = texts[0]!.getBoundingClientRect()
    expect(picker.left).toBeGreaterThanOrEqual(title.right)
    expect(picker.top).toBeLessThan(title.bottom)
    for (const text of texts) expect(whole(text), text.textContent ?? '').toBe(true)
  }
})
