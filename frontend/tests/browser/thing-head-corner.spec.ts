// The Thing page's header on a phone: the switch and the ⋮ share the title's
// line and nothing else. The path and the chips run under them across the
// whole width. In the header's old two columns the actions' column stood empty
// under the ⋮ down to the chips, while the path and the chips wrapped in the
// column beside it: the demo's "Home Assistant server" read its path on two
// lines ("Home › First floor ›" / "Study › Network cabinet") in a 196px
// column of a 334px header. Measured in Chromium.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'
import { workspaceStore } from '../../src/api/client'
import ThingHeader from '../../src/components/ThingHeader.vue'
import { thing } from '../components/lists-support'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const DEMO_PATH = ['Home', 'First floor', 'Study', 'Network cabinet']

async function open(
  width: number,
  places: string[],
  className = 'Home server',
  name = 'Home Assistant server',
  /** The page's content width beside the app's sidebar, when there is one. */
  content?: number,
) {
  await page.viewport(width, 800)
  // An owner: the whole set of actions (Move, Edit, the switch, the ⋮; on a
  // phone the switch and the ⋮).
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  // A page's column: the shell's 16px either side.
  const column = document.createElement('div')
  column.style.cssText = 'padding: 0 16px'
  if (content) column.style.width = `${content + 32}px`
  document.body.append(column)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  wrapper = mount(ThingHeader, {
    props: {
      thing: {
        ...thing(name),
        status: 'owned',
        asset_label: '000-451',
        classes: [{ id: 'c-1', name: className }],
        path: places.map((name, index) => ({ id: `p-${index}`, name, is_place: true })),
        contents_value: {
          parts: [],
          inside: [{ currency: 'EUR', total: '84.89' }],
          total: [{ currency: 'EUR', total: '84.89' }],
          own: [],
          with_self: [],
          unpriced: 0,
        },
      } as never,
    },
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

const header = () => document.querySelector('.t-head') as HTMLElement
const box = (selector: string) =>
  (header().querySelector(selector) as HTMLElement).getBoundingClientRect()

describe.each([360, 390])('at %ipx', (width) => {
  it("the actions stand on the title's line; the path and the chips use the whole width under them", async () => {
    await open(width, DEMO_PATH)
    const head = header().getBoundingClientRect()
    const actions = box('.ik-page-header__actions')
    const title = box('h1')
    expect(actions.top, "on the title's first line").toBeLessThan(title.top + 28)
    // The path, and the chips' row with its first chip: the copy's 14px inset
    // from the brand bar, then to the header's right edge (the row's bleed,
    // which keeps focus rings unclipped, may reach a few px past it).
    const firstChip = header().querySelector('.ik-scroll-row__track > *') as HTMLElement
    for (const [part, meta, start] of [
      ['path', box('nav[aria-label="Where it lives"]'), box('nav[aria-label="Where it lives"]')],
      ['chips', box('.t-head__chips'), firstChip.getBoundingClientRect()],
    ] as const) {
      expect(meta.top, `${part} under the actions`).toBeGreaterThanOrEqual(actions.bottom - 4)
      expect(start.top, `${part} under the actions`).toBeGreaterThanOrEqual(actions.bottom)
      expect(start.left - head.left, part).toBeCloseTo(14, 0)
      expect(meta.right, `${part} reaches the right edge`).toBeGreaterThan(head.right - 1)
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
  })
})

it('at 390px the demo path reads on one line', async () => {
  await open(390, DEMO_PATH)
  expect(lineTops(nav())).toHaveLength(1)
})

it('at 768px a long name wraps beside the actions, which stay on its first line', async () => {
  // A tablet's full set (Move, Edit, the switch, the ⋮) in the 502px the
  // sidebar leaves: under `auto` they dropped under a name that needed the width.
  await open(768, DEMO_PATH, 'Home server', 'Home Assistant server', 502)
  const actions = box('.ik-page-header__actions')
  const title = box('h1')
  expect(actions.top, "on the title's first line").toBeLessThan(title.top + 28)
  expect(lineTops(header().querySelector('h1') as HTMLElement).length).toBeGreaterThanOrEqual(2)
  expect(box('nav[aria-label="Where it lives"]').top).toBeGreaterThanOrEqual(actions.bottom)
})

it("at 1280px the actions stay on the title's line and the title on one line", async () => {
  await open(1280, DEMO_PATH)
  const actions = box('.ik-page-header__actions')
  const title = box('h1')
  expect(Math.abs(actions.top + actions.height / 2 - (title.top + 14))).toBeLessThan(2)
  expect(lineTops(header().querySelector('h1') as HTMLElement)).toHaveLength(1)
  expect(lineTops(nav())).toHaveLength(1)
})
