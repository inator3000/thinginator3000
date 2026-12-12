// A Thing's page cuts a tile's value past its fourth line with "…" instead
// of stretching the row: a 200-character model (the most the field takes)
// was 14 lines tall, and every tile beside it with it. A cut value can still
// be read whole, the audit's point that made values whole
// (thing-values-whole.spec.ts): in its tooltip, and shown in place by a
// click or a tap, or Enter or Space; another folds it. A value that fits
// stays plain text, with no button, Tab stop or tooltip. A class's values
// are tiles too and are cut the same way. In Chromium with the kit's
// stylesheet and the page's own.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { defineComponent, h, nextTick, ref } from 'vue'
import type { Thing } from '../../src/api/contracts'
import ThingDetailsCard from '../../src/components/ThingDetailsCard.vue'
import { openThingPage, thing, thingPageRouter } from '../components/thing-page-support'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

/** 200 characters, the most a model takes. */
const LONG = 'Kraken Elite 360 (RL-KN36E-B2) Black '.repeat(6).slice(0, 200)
const IMEI = '356938035643809'
const AIO = thing({ name: 'AIO', manufacturer: 'NZXT', model: LONG, serial_number: IMEI })

const NOTES_CLASS = {
  id: '019f0000-0000-7000-8000-0000000000f1',
  name: 'Cooling',
  description: null,
  fields: [
    {
      id: '019f0000-0000-7000-8000-0000000000f2',
      name: 'Notes',
      type: 'text',
      unit: null,
      required: false,
      value: LONG,
      missing: false,
      slot: null,
    },
    {
      id: '019f0000-0000-7000-8000-0000000000f3',
      name: 'Manual',
      type: 'url',
      unit: null,
      required: false,
      // A site far wider than its tile.
      value: `https://${'a'.repeat(60)}.${'b'.repeat(60)}.example/manual.pdf`,
      missing: false,
      slot: null,
    },
  ],
}

let shown = AIO
let wrapper: { unmount: () => void } | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  shown = AIO
  document.body.innerHTML = ''
  localStorage.clear()
  window.getSelection()?.removeAllRanges()
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

async function open(width = 1280, height = 900) {
  await page.viewport(width, height)
  localStorage.setItem('thinginator.editMode', 'off')
  wrapper = await openThingPage(api, () => shown)
  // Where a value is cut depends on the kit's face, not the fallback's.
  await document.fonts.ready
  await settle()
}

/** The tile under `label`, and its value. */
function tile(label: string): { tile: HTMLElement; value: HTMLElement } {
  const found = [...document.querySelectorAll<HTMLElement>('.t-spec')].find(
    (one) => one.querySelector('.t-spec__label')?.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no ${label} tile`)
  return { tile: found, value: found.querySelector<HTMLElement>('.t-spec__value')! }
}

/** Whether an element shows all of its text: nothing overflows its box. */
const whole = (el: HTMLElement) =>
  el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1

const lineHeight = (el: HTMLElement) => parseFloat(getComputedStyle(el).lineHeight)

/** Where the kit's Inter (its Latin face) is served from, as a FontFace source. */
function interSource(): string {
  for (const sheet of document.styleSheets) {
    let rules: CSSRuleList
    try {
      rules = sheet.cssRules
    } catch {
      continue
    }
    for (const rule of rules) {
      if (!(rule instanceof CSSFontFaceRule)) continue
      if (rule.style.getPropertyValue('font-family').replace(/["']/g, '').trim() !== 'Inter')
        continue
      const found = /url\((['"]?)([^'")]*Inter-Variable\.woff2[^'")]*)\1\)/.exec(
        rule.style.getPropertyValue('src'),
      )
      if (found) return `url(${new URL(found[2]!, sheet.href ?? document.baseURI).href})`
    }
  }
  throw new Error("no @font-face for the kit's Inter")
}

/** The tallest a tile may be: its label and four lines of its value. */
function fourLineTile(el: HTMLElement): number {
  const style = getComputedStyle(el)
  const label = el.querySelector<HTMLElement>('.t-spec__label')!
  const value = el.querySelector<HTMLElement>('.t-spec__value')!
  const frame = ['paddingTop', 'paddingBottom', 'borderTopWidth', 'borderBottomWidth'] as const
  return (
    frame.reduce((sum, side) => sum + parseFloat(style[side]), 0) +
    label.offsetHeight +
    parseFloat(style.rowGap) +
    4 * lineHeight(value)
  )
}

describe("a Thing page's long values", () => {
  for (const [width, height] of [
    [1280, 900],
    [390, 844],
  ] as const) {
    it(`at ${width} end in "…" after four lines, and the row is no taller`, async () => {
      await open(width, height)
      const model = tile('Model')
      expect(model.value.textContent).toBe(LONG)
      expect(model.value.clientHeight).toBeLessThanOrEqual(4 * lineHeight(model.value) + 1)
      expect(whole(model.value), 'the model is cut').toBe(false)
      // The row the model is in (all four tiles at 1280, Model and Serial at 390).
      for (const label of ['Model', 'Serial number']) {
        expect(tile(label).tile.offsetHeight, label).toBeLessThanOrEqual(
          fourLineTile(model.tile) + 1,
        )
      }
    })

    it(`at ${width} are whole in the tooltip and on a click; another click folds them`, async () => {
      await open(width, height)
      const { value } = tile('Model')
      expect(value.title).toBe(LONG)
      expect(value.getAttribute('role')).toBe('button')
      expect(value.getAttribute('aria-expanded')).toBe('false')

      await userEvent.click(value)
      await settle()
      expect(value.getAttribute('aria-expanded')).toBe('true')
      expect(whole(value), 'shown whole').toBe(true)
      expect(value.hasAttribute('title'), 'no tooltip over the whole text').toBe(false)

      await userEvent.click(value)
      await settle()
      expect(value.getAttribute('aria-expanded')).toBe('false')
      expect(whole(value), 'cut again').toBe(false)
      expect(value.title).toBe(LONG)
    })
  }

  it('stay cut beside one unfolded in their row, no lines showing past the "…"', async () => {
    const maker = 'Hewlett Packard Enterprise Development LP '.repeat(5).slice(0, 200)
    shown = thing({ ...AIO, manufacturer: maker })
    await open()
    await userEvent.click(tile('Model').value)
    await settle()
    const { value } = tile('Manufacturer')
    // The row is now as tall as the whole model; the manufacturer's box is still four lines.
    expect(tile('Manufacturer').tile.offsetHeight).toBeGreaterThan(
      fourLineTile(tile('Manufacturer').tile),
    )
    expect(value.clientHeight).toBeLessThanOrEqual(4 * lineHeight(value) + 1)
    expect(value.getAttribute('aria-expanded')).toBe('false')
  })

  it('are measured again as the tile narrows: one that fit is cut, with its button and tooltip', async () => {
    // Four lines of a 162px tile at 390, five of a 147px one at 360.
    const model = 'Kraken Elite 360 (RL-KN36E-B2) Black Kraken Elite 360 (RL-KN36E-B2) Black'.slice(
      0,
      63,
    )
    shown = thing({ ...AIO, model })
    await open(390, 844)
    const { value } = tile('Model')
    expect(whole(value), 'whole at 390').toBe(true)
    expect(value.hasAttribute('role')).toBe(false)

    await page.viewport(360, 800)
    await vi.waitFor(() => expect(value.getAttribute('role')).toBe('button'))
    expect(whole(value), 'cut at 360').toBe(false)
    expect(value.title).toBe(model)
  })

  it('are measured again when edited: a value that filled four lines and grew a fifth is cut', async () => {
    // A word a line in a 150px tile: four fill its four lines, a fifth is past
    // them, and the box stays four lines tall all along.
    const four = 'Aaaaaaaaaaaa Bbbbbbbbbbbb Cccccccccccc Dddddddddddd'
    const current = ref(thing({ ...AIO, model: four }) as unknown as Thing)
    const Host = defineComponent({
      setup: () => () =>
        h('div', { style: 'width: 400px' }, [h(ThingDetailsCard, { thing: current.value })]),
    })
    await page.viewport(1280, 900)
    wrapper = mount(Host, { attachTo: document.body })
    await document.fonts.ready
    await settle()
    const { value } = tile('Model')
    expect(whole(value), 'four lines fit').toBe(true)
    expect(value.hasAttribute('role')).toBe(false)

    current.value = thing({ ...AIO, model: `${four} Eeeeeeeeeeee` }) as unknown as Thing
    await nextTick()
    await settle()
    expect(whole(value), 'a fifth line is cut').toBe(false)
    expect(value.getAttribute('role')).toBe('button')
    expect(value.title).toBe(`${four} Eeeeeeeeeeee`)
  })

  it("are measured again when the kit's face arrives after the fallback's", async () => {
    // A first visit measures in the fallback face while Inter loads (swap).
    // Its line height is the size's, not the glyphs': the box stays four
    // lines tall either way, and only the font's arrival says it is cut now.
    // Inter at 70% stands in for a narrower fallback; the same face at full
    // size arrives after the tile is drawn.
    const url = interSource()
    const early = new FontFace('TileEarly', url, { weight: '100 900', sizeAdjust: '70%' })
    const late = new FontFace('TileLate', url, { weight: '100 900' })
    await early.load()
    document.fonts.add(early)
    try {
      // About 4.8 lines of Inter, 3.4 of the narrower face, with no space to break at.
      const serial = 'a'.repeat(89)
      const Host = defineComponent({
        setup: () => () =>
          h('div', { style: "width: 400px; font-family: 'TileLate', 'TileEarly'" }, [
            h(ThingDetailsCard, { thing: thing({ ...AIO, model: serial }) as unknown as Thing }),
          ]),
      })
      await page.viewport(1280, 900)
      wrapper = mount(Host, { attachTo: document.body })
      await settle()
      const { value } = tile('Model')
      expect(whole(value), 'whole in the narrower face').toBe(true)
      expect(value.hasAttribute('role')).toBe(false)

      document.fonts.add(late)
      await late.load()
      await vi.waitFor(() => expect(value.getAttribute('role')).toBe('button'))
      expect(whole(value), 'cut in Inter').toBe(false)
      expect(value.title).toBe(serial)
    } finally {
      document.fonts.delete(early)
      document.fonts.delete(late)
    }
  })

  it('unfold and fold from the keyboard: Tab reaches the cut one, Enter and Space', async () => {
    await open()
    const { value } = tile('Model')
    value.focus()
    expect(document.activeElement).toBe(value)
    expect(value.tabIndex).toBe(0)
    await userEvent.keyboard('{Enter}')
    await settle()
    expect(value.getAttribute('aria-expanded')).toBe('true')
    expect(whole(value)).toBe(true)
    await userEvent.keyboard(' ')
    await settle()
    expect(value.getAttribute('aria-expanded')).toBe('false')
    expect(whole(value)).toBe(false)
  })

  it('that fit stay plain text: no button, no Tab stop, no tooltip', async () => {
    await open(390, 844)
    for (const label of ['Quantity', 'Manufacturer', 'Serial number']) {
      const { value } = tile(label)
      expect(whole(value), label).toBe(true)
      expect(value.hasAttribute('role'), `${label} role`).toBe(false)
      expect(value.hasAttribute('tabindex'), `${label} tabindex`).toBe(false)
      expect(value.hasAttribute('title'), `${label} title`).toBe(false)
    }
  })

  it('stay as they are when some of the text is selected, to be copied', async () => {
    await open()
    const { value } = tile('Model')
    window.getSelection()!.selectAllChildren(value)
    value.click()
    await settle()
    expect(value.getAttribute('aria-expanded')).toBe('false')
    expect(window.getSelection()!.toString()).toBe(LONG)
  })

  it('start folded on the next Thing the page shows', async () => {
    await open()
    await userEvent.click(tile('Model').value)
    await settle()
    expect(tile('Model').value.getAttribute('aria-expanded')).toBe('true')

    const next = 'Noctua NH-D15 chromax.black dual-tower CPU cooler '.repeat(4).slice(0, 200)
    shown = thing({ ...AIO, id: '019f0000-0000-7000-8000-0000000000e9', model: next })
    await thingPageRouter().push(`/things/${shown.id}`)
    await vi.waitFor(() => expect(tile('Model').value.textContent).toBe(next))
    await settle()
    const { value } = tile('Model')
    expect(value.getAttribute('aria-expanded')).toBe('false')
    expect(whole(value)).toBe(false)
  })

  it('of a class are cut the same way; a long link keeps its own one-line cut', async () => {
    shown = thing({
      ...AIO,
      model: 'Kraken Elite 360',
      classes: [{ id: NOTES_CLASS.id, name: NOTES_CLASS.name }],
      applied_classes: [NOTES_CLASS],
    })
    await open()
    const notes = tile('Notes')
    expect(notes.value.textContent).toBe(LONG)
    expect(notes.value.clientHeight).toBeLessThanOrEqual(4 * lineHeight(notes.value) + 1)
    expect(notes.value.title).toBe(LONG)
    await userEvent.click(notes.value)
    await settle()
    expect(notes.value.getAttribute('aria-expanded')).toBe('true')
    expect(whole(notes.value)).toBe(true)

    // The link's site on one line, cut with its own "…", the address in its
    // title: no four lines of it, and no button around the link.
    const manual = tile('Manual')
    const site = manual.value.querySelector<HTMLElement>('a .t-link__site')!
    expect(site.offsetHeight).toBeLessThanOrEqual(lineHeight(manual.value) + 1)
    expect(site.scrollWidth).toBeGreaterThan(site.clientWidth)
    expect(manual.value.querySelector('a')!.title).toBe(NOTES_CLASS.fields[1]!.value)
    expect(manual.value.hasAttribute('role')).toBe(false)
  })
})
