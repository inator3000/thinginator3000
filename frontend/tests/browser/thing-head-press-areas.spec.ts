// The Thing page's header: the path's crumbs, and under them the Asset ID
// chip, 6px apart. Each answers a press across a 24px band centred on it
// (WCAG 2.5.8's circle), so neither takes the other's: the chip's press area
// once reached up over the crumbs' and left "Garage" 20px. Measured in
// Chromium by where a press lands.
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

/** How tall a band centred on the control still lands on it, in its middle column. */
function centredPress(element: Element): number {
  const box = element.getBoundingClientRect()
  const x = box.left + Math.min(box.width / 2, 12)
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

describe.each([[1280], [390]])('at %ipx', (width) => {
  it('the crumbs and the Asset ID chip under them each answer 24px tall', async () => {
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
          asset_label: '000-007',
          path: [
            { id: 'p-garage', name: 'Garage', is_place: true },
            { id: 'p-rack', name: 'Rack', is_place: true },
          ],
        } as never,
      },
      global: { plugins: [router, createPinia()] },
      attachTo: document.body,
    })
    await flushPromises()
    const crumbs = [...document.querySelectorAll('.t-head__crumb')]
    expect(crumbs.map((one) => one.textContent?.trim())).toEqual(['Garage', 'Rack'])
    for (const crumb of crumbs) expect(centredPress(crumb)).toBeGreaterThanOrEqual(TARGET)
    expect(centredPress(document.querySelector('.t-asset') as Element)).toBeGreaterThanOrEqual(
      TARGET,
    )
  })
})
