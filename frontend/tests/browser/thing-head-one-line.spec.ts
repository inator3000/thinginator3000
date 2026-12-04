// The Thing page's header on a phone: where it lives on one line, and the
// chips on one row. The demo's "Home Assistant server" once read its path on
// two lines ("Home › First floor › Study ›" / "Network cabinet") and its chips
// (000-451, Owned, Home server, €84.89 inside) on three. Now the places
// between fold into a "…" button that names them and opens the whole path,
// and the chips scroll sideways in their order. Measured in Chromium.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'
import ThingHeader from '../../src/components/ThingHeader.vue'
import { thing } from '../components/lists-support'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const DEMO_PATH = ['Home', 'First floor', 'Study', 'Network cabinet']
const DEEP_PATH = [
  'Home',
  'Ground floor',
  'Garage',
  'Workbench wall',
  'Tall shelving unit',
  'Box of spare network cables',
]

/** The demo's Thing, at `places` (ids by depth, as a Move keeps a place's id at its depth only by chance). */
function thingIn(places: string[], className = 'Home server') {
  return {
    ...thing('Home Assistant server'),
    status: 'owned',
    asset_label: '000-451',
    classes: [{ id: 'c-1', name: className }],
    path: places.map((name) => ({ id: `p-${name}`, name, is_place: true })),
    contents_value: {
      parts: [],
      inside: [{ currency: 'EUR', total: '84.89' }],
      total: [{ currency: 'EUR', total: '84.89' }],
      own: [],
      with_self: [],
      unpriced: 0,
    },
  }
}

/** Lets the header measure and fold. */
async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 60))
  await flushPromises()
}

async function open(width: number, places: string[], className = 'Home server') {
  await page.viewport(width, 800)
  // A page's column: the shell's 16px either side.
  const column = document.createElement('div')
  column.style.cssText = 'padding: 0 16px'
  document.body.append(column)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  wrapper = mount(ThingHeader, {
    props: { thing: thingIn(places, className) as never },
    global: { plugins: [router, createPinia()] },
    attachTo: column,
  })
  await flushPromises()
  await document.fonts.ready
  await new Promise((resolve) => setTimeout(resolve, 60))
  await flushPromises()
}

const nav = () => document.querySelector('nav[aria-label="Where it lives"]') as HTMLElement

/** The tops of the boxes of the visible text in `element`, one per line. */
function lineTops(element: Element): number[] {
  const range = document.createRange()
  range.selectNodeContents(element)
  const tops: number[] = []
  for (const rect of range.getClientRects()) {
    if (rect.width < 0.5) continue
    if (!tops.some((top) => Math.abs(top - rect.top) < 4)) tops.push(rect.top)
  }
  return tops
}

/** The chips in the kit's row (its track holds them). */
function chipsOf(row: HTMLElement): HTMLElement[] {
  return [...(row.querySelector('.ik-scroll-row__track') as HTMLElement).children] as HTMLElement[]
}

/** Whether the chips stand on one row: their middles level (chips of 20px and 22px). */
function oneRow(chips: Element[]): boolean {
  const middles = chips.map((chip) => {
    const box = chip.getBoundingClientRect()
    return box.top + box.height / 2
  })
  return middles.every((middle) => Math.abs(middle - middles[0]!) < 1.5)
}

/** What a screen reader reads of the path: its links' and buttons' names, in order. */
function spoken(): string {
  return [...nav().querySelectorAll('a, button')]
    .map((one) => one.getAttribute('aria-label') ?? one.textContent?.trim())
    .join(' | ')
}

describe('at 390px', () => {
  it('the demo path stays on one line, its places between folded into a "…" that names them', async () => {
    await open(390, DEMO_PATH)
    const line = nav()
    expect(lineTops(line), 'one line').toHaveLength(1)
    expect(line.scrollWidth).toBeLessThanOrEqual(line.clientWidth + 0.5)
    const names = [...line.querySelectorAll('a')].map((a) => a.textContent?.trim())
    expect(names[0]).toBe('Home')
    expect(names.at(-1)).toBe('Network cabinet')
    // The nearest place reads whole.
    const nearest = [...line.querySelectorAll('.t-head__name')].at(-1) as HTMLElement
    expect(nearest.scrollWidth).toBeLessThanOrEqual(nearest.clientWidth + 0.5)
    // Every place is there for a screen reader, in order.
    const read = spoken()
    let at = -1
    for (const place of DEMO_PATH) {
      const next = read.indexOf(place, at + 1)
      expect(next, `${place} in "${read}"`).toBeGreaterThan(at)
      at = next
    }
    expect(line.getAttribute('title')).toBe(DEMO_PATH.join(' › '))
  })

  it('a deep path keeps the first and the nearest place, the nearest cut last; the "…" opens the whole path', async () => {
    await open(390, DEEP_PATH)
    const line = nav()
    expect(lineTops(line), 'one line').toHaveLength(1)
    const links = [...line.querySelectorAll('a')].map((a) => a.textContent?.trim())
    expect(links[0]).toBe('Home')
    expect(links.at(-1)).toBe('Box of spare network cables')
    const fold = line.querySelector('button') as HTMLButtonElement
    const box = fold.getBoundingClientRect()
    expect(box.width).toBeGreaterThan(4)
    expect(box.right).toBeLessThanOrEqual(line.getBoundingClientRect().right)
    fold.focus()
    fold.click()
    await flushPromises()
    expect([...line.querySelectorAll('a')].map((a) => a.textContent?.trim())).toEqual(DEEP_PATH)
    expect(line.querySelector('button')).toBeNull()
    // The "…" is gone: focus goes on to the first place it held, not to the page.
    const firstFolded = DEEP_PATH.find((place) => !links.includes(place))
    expect(document.activeElement?.closest('nav')).toBe(line)
    expect(document.activeElement?.textContent?.trim()).toBe(firstFolded)
    for (const name of line.querySelectorAll('.t-head__name'))
      expect(name.scrollWidth, name.textContent ?? '').toBeLessThanOrEqual(name.clientWidth + 0.5)
  })

  it('the chips stay on one row in their order, and each can be scrolled to whole', async () => {
    await open(390, DEMO_PATH, 'Home server for automations and backups')
    const row = document.querySelector('.t-head__chips') as HTMLElement
    const chips = chipsOf(row)
    const texts = chips.map((chip) => chip.textContent?.replace(/\s+/g, ' ').trim())
    expect(texts[0]).toBe('000-451')
    expect(texts[1]).toBe('Owned')
    expect(texts[2]).toBe('Home server for automations and backups')
    expect(texts.at(-1)).toContain('84.89')
    expect(oneRow(chips), 'one row').toBe(true)
    expect(row.scrollWidth, 'more than the row shows').toBeGreaterThan(row.clientWidth)
    // While it hides chips the row is a Tab stop: a named group, not an unnamed stop.
    const stop = row.querySelector('[tabindex="0"]') ?? row
    expect(stop.getAttribute('tabindex')).toBe('0')
    expect(stop.getAttribute('role')).toBe('group')
    expect(stop.getAttribute('aria-label')).toBe('About this Thing')
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
    for (const chip of chips) {
      chip.scrollIntoView({ inline: 'nearest', block: 'nearest' })
      const box = chip.getBoundingClientRect()
      const view = row.getBoundingClientRect()
      expect(box.left, chip.textContent ?? '').toBeGreaterThanOrEqual(view.left - 0.5)
      expect(box.right, chip.textContent ?? '').toBeLessThanOrEqual(view.right + 0.5)
    }
    // No scrollbar takes a line's height.
    expect(row.offsetHeight - row.clientHeight).toBe(0)
  })
})

describe.each([
  [360, DEMO_PATH],
  [520, DEEP_PATH],
])('at %ipx, with a place showing before the "…"', (width, places) => {
  it('pressing it hands focus to the first place it held, not to one already showing', async () => {
    await open(width, places)
    const line = nav()
    const shown = [...line.querySelectorAll('a')].map((a) => a.textContent?.trim())
    expect(
      line.querySelectorAll('.t-head__step--middle').length,
      'a middle place shows',
    ).toBeGreaterThan(0)
    const fold = line.querySelector('button') as HTMLButtonElement
    fold.focus()
    fold.click()
    await flushPromises()
    expect(document.activeElement?.textContent?.trim()).toBe(
      places.find((place) => !shown.includes(place)),
    )
  })
})

describe('after a Move, on the same page', () => {
  const SHALLOW = ['Home', 'Hall', 'Shelf']
  async function moveTo(places: string[]) {
    await wrapper!.setProps({ thing: thingIn(places) as never })
    await settle()
  }

  it('a folded path that now fits shows every place, with no "…"', async () => {
    await open(390, DEEP_PATH)
    expect(nav().querySelector('button'), 'folded first').not.toBeNull()
    await moveTo(SHALLOW)
    expect([...nav().querySelectorAll('a')].map((a) => a.textContent?.trim())).toEqual(SHALLOW)
    expect(nav().querySelector('button')).toBeNull()
    expect(lineTops(nav())).toHaveLength(1)
  })

  it('from one deep place to another, the new path folds on one line', async () => {
    await open(390, DEEP_PATH)
    expect(nav().querySelector('button'), 'folded first').not.toBeNull()
    await moveTo([
      'Home',
      'Attic',
      'Christmas boxes',
      'Big red box',
      'Lights bag',
      'String lights tangle',
    ])
    expect(lineTops(nav()), 'one line').toHaveLength(1)
    expect(nav().scrollWidth).toBeLessThanOrEqual(nav().clientWidth + 0.5)
    expect(nav().querySelector('button'), 'folded').not.toBeNull()
  })

  it('an opened path closes: the new one folds again on one line', async () => {
    await open(390, DEEP_PATH)
    ;(nav().querySelector('button') as HTMLButtonElement).click()
    await settle()
    expect(nav().classList.contains('t-head__path--open'), 'opened first').toBe(true)
    await moveTo(['Home', 'First floor', 'Study room', 'Network cabinet', 'Top shelf'])
    expect(nav().classList.contains('t-head__path--open')).toBe(false)
    expect(lineTops(nav()), 'one line').toHaveLength(1)
    expect(nav().querySelector('button'), 'folded again').not.toBeNull()
  })
})

describe.each([360, 768, 1280])('at %ipx', (width) => {
  it('the path and the chips each take one line', async () => {
    await open(width, DEEP_PATH, 'Home server for automations and backups')
    expect(lineTops(nav())).toHaveLength(1)
    const chips = chipsOf(document.querySelector('.t-head__chips') as HTMLElement)
    expect(oneRow(chips), 'one row').toBe(true)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
  })
})

it('at 1280px a path that fits shows every place, with no "…"', async () => {
  await open(1280, DEMO_PATH)
  expect([...nav().querySelectorAll('a')].map((a) => a.textContent?.trim())).toEqual(DEMO_PATH)
  expect(nav().querySelector('button')).toBeNull()
})
