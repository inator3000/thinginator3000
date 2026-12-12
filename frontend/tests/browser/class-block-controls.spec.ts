// A class's card on a Thing page holds the page's sort and its Rows / Cards
// switch: in its header's row while it holds them with the class's name
// whole, on a line of their own under it when not, the switch at the right
// edge either way. Wherever they stand the pill is as tall as the switch beside it,
// its text the same size, the two on one line; on a phone the switch is its
// icons alone (36px squares, named and titled by their views), as tall as
// the phone's 36px pill. In words it was 30px beside it. Measured in
// Chromium with the kit's and the app's styles.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { mount } from '@vue/test-utils'
import { page } from 'vitest/browser'
import { afterEach, expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { AppliedClass } from '../../src/api/contracts'
import ClassBlock from '../../src/components/ClassBlock.vue'
import { provideEditMode } from '../../src/lib/editMode'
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

async function open(width: number, name = 'Server', sortable = true, edit = true) {
  await page.viewport(width, 800)
  await Promise.all([
    document.fonts.load('600 13px Inter'),
    document.fonts.load('700 12.5px "JetBrains Mono"'),
  ])
  const Host = defineComponent({
    setup() {
      provideThingDrag()
      provideEditMode(ref(edit))
      const sort = useStoredSort('test.class-block.sort')
      return () =>
        h(ClassBlock, { block: { ...block, name }, view: 'rows', sort, controls: true, sortable })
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

// Where the header's row puts its actions: the right inset, reached into by
// the actions' overhang (a glyph's padding). The title's on the left inset.
function edges(card: HTMLElement) {
  const style = getComputedStyle(card)
  const rect = card.getBoundingClientRect()
  const inset = Number.parseFloat(style.getPropertyValue('--ik-card-inset'))
  const overhang = Number.parseFloat(style.getPropertyValue('--ik-card-action-overhang'))
  return {
    left: rect.left + Number.parseFloat(style.borderLeftWidth) + inset,
    right: rect.right - Number.parseFloat(style.borderRightWidth) - inset + overhang,
  }
}

const LONG = 'Network attached storage enclosure'
const LONGER = 'Network attached storage rack enclosure'

// A Thing page out of edit mode (no pencil): a class card with nothing to
// sort had its switch alone on a row under the title, at the left edge.
it.each([
  [390, 'Server', true],
  [360, 'Server', true],
  [1280, 'Server', true],
  [390, LONGER, false],
  [360, LONG, false],
])(
  'at %i a card named %j with nothing to sort has its switch on the right (in the header: %s)',
  async (width, name, header) => {
    await open(width, name, false, false)
    expect(shown('[role="group"][aria-label="Sort"]')).toHaveLength(0)
    const views = shown('[aria-label="Rows or cards"]')
    expect(views).toHaveLength(1)
    const view = views[0]
    const card = view.closest('.ik-card') as HTMLElement
    const title = card.querySelector('.ik-card__title') as HTMLElement
    expect(title.scrollWidth, 'the name whole').toBeLessThanOrEqual(title.clientWidth)
    const v = view.getBoundingClientRect()
    expect(Math.abs(v.right - edges(card).right), `right ${v.right}`).toBeLessThanOrEqual(1)
    expect(!!view.closest('.ik-card__header')).toBe(header)
    const t = title.getBoundingClientRect()
    if (header)
      expect(Math.abs(middle(v) - middle(t)), "on the title's line").toBeLessThanOrEqual(2)
    else expect(v.top).toBeGreaterThanOrEqual(t.bottom)
  },
)

it.each([
  [1280, 'Server', true],
  [390, 'Server', true],
  [390, LONG, false],
  [320, LONG, false],
])(
  'at %i a card named %j keeps the sort left of the switch, the switch on the right (in the header: %s)',
  async (width, name, header) => {
    await open(width, name, true, false)
    const [pill] = shown('[role="group"][aria-label="Sort"]')
    const [view] = shown('[aria-label="Rows or cards"]')
    const card = view.closest('.ik-card') as HTMLElement
    const title = card.querySelector('.ik-card__title') as HTMLElement
    expect(title.scrollWidth, 'the name whole').toBeLessThanOrEqual(title.clientWidth)
    const [p, v] = [pill.getBoundingClientRect(), view.getBoundingClientRect()]
    expect(Math.abs(v.right - edges(card).right), `right ${v.right}`).toBeLessThanOrEqual(1)
    expect(v.left).toBeGreaterThan(p.right)
    expect([!!pill.closest('.ik-card__header'), !!view.closest('.ik-card__header')]).toEqual([
      header,
      header,
    ])
    if (!header) {
      expect(Math.abs(p.left - edges(card).left), `left ${p.left}`).toBeLessThanOrEqual(1)
      expect(p.top).toBeGreaterThanOrEqual(title.getBoundingClientRect().bottom)
    }
  },
)

// Under the title the switch moves back into the header as soon as the
// header holds it beside the name: with no pencil there is no gap to keep
// before it (the card grew, as a phone turned or a window widened).
it('a switch under the title moves back into the header once the card is wide enough', async () => {
  await open(360, LONG, false, false)
  const inHeader = () => !!shown('[aria-label="Rows or cards"]')[0]?.closest('.ik-card__header')
  expect(inHeader()).toBe(false)
  await page.viewport(392, 800)
  await new Promise((resolve) => setTimeout(resolve, 200))
  await new Promise((resolve) => requestAnimationFrame(resolve))
  expect(inHeader()).toBe(true)
})
