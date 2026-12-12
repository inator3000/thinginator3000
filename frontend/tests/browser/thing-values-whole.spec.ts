// A Thing's page shows its values whole: a long Manufacturer, Model or
// Serial number (a 15-digit IMEI, a server's serial) and the price's line
// total wrap in their tile or row instead of ending in "…", which in view
// mode left no way to read them but the edit form. At 1280 and 390, in
// Chromium with the kit's stylesheet and the page's own.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { openThingPage, thing } from '../components/thing-page-support'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  purchases: vi.fn(async () => ({ items: [], stats: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

const SERIAL = 'S3RV3R-0002-XYZ-LONGSERIAL-000000042'
const MODEL = 'PowerEdge R760xs Rack Server 2U'
const MANUFACTURER = 'Hewlett Packard Enterprise Development'
const SERVER = thing({
  name: 'Server',
  manufacturer: MANUFACTURER,
  model: MODEL,
  serial_number: SERIAL,
  price: '1234567.89',
  currency: 'UAH',
  quantity: 120,
})

let wrapper: Awaited<ReturnType<typeof openThingPage>> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

/** Whether an element shows all of its text: nothing overflows its box. */
const whole = (el: HTMLElement) =>
  el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1

/** The Details tile's value under `label`. */
function tileValue(label: string): HTMLElement {
  const tile = [...document.querySelectorAll<HTMLElement>('.t-spec')].find(
    (one) => one.querySelector('.t-spec__label')?.textContent?.trim() === label,
  )
  if (!tile) throw new Error(`no ${label} tile`)
  return tile.querySelector<HTMLElement>('.t-spec__value')!
}

/** The Purchase row's value next to `label`. */
function rowValue(label: string): HTMLElement {
  const term = [...document.querySelectorAll('dt')].find((dt) => dt.textContent?.trim() === label)
  if (!term) throw new Error(`no ${label} row`)
  return term.nextElementSibling as HTMLElement
}

describe("a Thing page's values", () => {
  for (const [width, height] of [
    [1280, 900],
    [390, 844],
  ] as const) {
    it(`at ${width} are shown whole, not cut with "…"`, async () => {
      await page.viewport(width, height)
      localStorage.setItem('thinginator.editMode', 'off')
      wrapper = await openThingPage(api, () => SERVER)
      await settle()

      for (const [label, text] of [
        ['Manufacturer', MANUFACTURER],
        ['Model', MODEL],
        ['Serial number', SERIAL],
      ] as const) {
        const value = tileValue(label)
        expect(value.textContent?.trim()).toBe(text)
        expect(whole(value), `${label} at ${width}`).toBe(true)
      }
      const price = rowValue('Price')
      expect(price.textContent?.replace(/\s+/g, ' ').trim()).toMatch(/× 120 = .*148,148,146\.80$/)
      expect(whole(price), `price at ${width}`).toBe(true)
    })
  }
})
