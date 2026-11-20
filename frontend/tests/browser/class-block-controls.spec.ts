// A class's card on a Thing page holds the page's sort and its Rows / Cards
// switch: in its header on a desktop, on a line of its own under it below
// 1024px. Wherever they stand the pill is as tall as the switch beside it,
// its text the same size, the two on one line; on a phone the switch is its
// icons alone (36px squares, named and titled by their views), as tall as
// the phone's 36px pill. In words it was 30px beside it. Measured in
// Chromium with the kit's and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { mount } from '@vue/test-utils'
import { page } from 'vitest/browser'
import { afterEach, expect, it } from 'vitest'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { AppliedClass } from '../../src/api/contracts'
import ClassBlock from '../../src/components/ClassBlock.vue'
import { provideThingDrag } from '../../src/lib/thingDrag'
import { useStoredSort } from '../../src/lib/view'

const block = {
  id: '019f0000-0000-7000-8000-0000000000b1',
  name: 'Server',
  description: null,
  fields: [],
} as unknown as AppliedClass

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  localStorage.clear()
  document.body.innerHTML = ''
})

async function open(width: number) {
  await page.viewport(width, 800)
  await Promise.all([
    document.fonts.load('600 13px Inter'),
    document.fonts.load('700 12.5px "JetBrains Mono"'),
  ])
  const Host = defineComponent({
    setup() {
      provideThingDrag()
      const sort = useStoredSort('test.class-block.sort')
      return () => h(ClassBlock, { block, view: 'rows', sort, controls: true, sortable: true })
    },
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
  })
  wrapper = mount(Host, { global: { plugins: [router] }, attachTo: document.body })
  await new Promise((resolve) => setTimeout(resolve, 200))
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

const shown = (selector: string) =>
  [...document.querySelectorAll<HTMLElement>(selector)].filter((one) => one.offsetWidth > 0)
const middle = (rect: DOMRect) => rect.top + rect.height / 2

it.each([390, 360, 320, 1280])(
  'at %i the sort pill and the view switch share a line, equally tall, their text one size',
  async (width) => {
    await open(width)
    const pills = shown('[role="group"][aria-label="Sort"]')
    const views = shown('[aria-label="Rows or cards"]')
    expect([pills.length, views.length]).toEqual([1, 1])
    const [pill, view] = [pills[0], views[0]]
    const [p, v] = [pill.getBoundingClientRect(), view.getBoundingClientRect()]
    expect(Math.abs(middle(p) - middle(v)), 'one line').toBeLessThanOrEqual(1)
    expect(v.left).toBeGreaterThanOrEqual(p.right)
    expect(Math.abs(p.height - v.height), `pill ${p.height}, view ${v.height}`).toBeLessThanOrEqual(
      0.5,
    )
    const size = (root: HTMLElement, selector: string) =>
      getComputedStyle(root.querySelector(selector) as HTMLElement).fontSize
    expect(size(pill, '.ik-select-chip__label')).toBe(size(view, '.ik-segments__label'))

    const segments = [...view.querySelectorAll<HTMLElement>('[role="radio"]')]
    if (width < 768) {
      expect(segments.map((one) => [one.getAttribute('aria-label'), one.title])).toEqual([
        ['Rows', 'Rows'],
        ['Cards', 'Cards'],
      ])
      for (const one of segments) {
        const rect = one.getBoundingClientRect()
        expect(Math.min(rect.width, rect.height)).toBeGreaterThanOrEqual(36)
      }
    } else {
      expect(segments.map((one) => one.textContent?.trim())).toEqual(['Rows', 'Cards'])
    }
  },
)
