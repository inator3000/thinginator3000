// The Thing page's header: the path's crumbs, and under them the Asset ID
// chip and the list chips, 6px apart. Each answers a press across a 24px band
// centred on it (WCAG 2.5.8's circle), so none takes another's: the chips'
// press areas once reached up over the crumbs' and left "Garage" 20px, and
// 15.5px beside a list chip. Measured in Chromium by where a press lands.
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

// Hit testing snaps to whole pixels at 1x: reaching 24px is half a pixel more.
const TARGET = 24.5

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** How tall a band centred on the control still lands on it, at one column `x`. */
function centredPressAt(element: Element, x: number): number {
  const box = element.getBoundingClientRect()
  const middle = box.top + box.height / 2
  const lands = (y: number) => {
    const hit = document.elementFromPoint(x, y)
    return !!hit && (hit === element || element.contains(hit))
  }
  let up = 0
  while (up < 40 && lands(middle - up - 0.25)) up += 0.25
  let down = 0
  while (down < 40 && lands(middle + down + 0.25)) down += 0.25
  return 2 * Math.min(up, down)
}

/** The shortest such band across the control's width, every 2px. */
function centredPress(element: Element): number {
  const box = element.getBoundingClientRect()
  let least = Number.POSITIVE_INFINITY
  for (let x = box.left + 1; x < box.right - 0.5; x += 2)
    least = Math.min(least, centredPressAt(element, x))
  return least
}

const ONE = ['Wishlist']
// More than the chips row shows at 390: it stays one line and scrolls, each
// chip answering where the row scrolls it into view.
const MANY = ['Wishlist', 'Garage tools to sort', 'Lend out', 'Sell in spring maybe']

describe.each([
  [1280, 'an Asset ID', '000-007', ONE],
  [390, 'an Asset ID', '000-007', ONE],
  [1280, 'no Asset ID', null, ONE],
  [390, 'no Asset ID', null, ONE],
  [390, 'no Asset ID and four lists', null, MANY],
  [390, 'an Asset ID and four lists', '000-007', MANY],
])('at %ipx with %s', (width, _, assetLabel, listNames) => {
  it('the crumbs and the chips under them each answer 24px tall', async () => {
    await page.viewport(width, 800)
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
    })
    wrapper = mount(ThingHeader, {
      props: {
        thing: {
          ...thing('eva-02'),
          status: 'owned',
          asset_label: assetLabel,
          path: [
            { id: 'p-garage', name: 'Garage', is_place: true },
            { id: 'p-rack', name: 'Rack', is_place: true },
            { id: 'p-shelf', name: 'Top shelf', is_place: true },
          ],
        } as never,
        lists: listNames.map((name, index) => ({ id: `l-${index}`, name })) as never,
      },
      global: { plugins: [router, createPinia()] },
      attachTo: document.body,
    })
    await flushPromises()
    const crumbs = [...document.querySelectorAll('.t-head__crumb')]
    expect(crumbs.map((one) => one.textContent?.trim())).toEqual(['Garage', 'Rack', 'Top shelf'])
    const chips = [...document.querySelectorAll('.t-asset, .t-head__list')]
    expect(chips).toHaveLength(listNames.length + (assetLabel ? 1 : 0))
    if (listNames === MANY) {
      const row = document.querySelector('.t-head__chips') as HTMLElement
      expect(row.scrollWidth, 'the chips row scrolls').toBeGreaterThan(row.clientWidth)
    }
    for (const one of [...crumbs, ...chips]) {
      one.scrollIntoView({ inline: 'nearest', block: 'nearest' })
      expect(centredPress(one), one.textContent?.trim()).toBeGreaterThanOrEqual(TARGET)
    }
  })
})
