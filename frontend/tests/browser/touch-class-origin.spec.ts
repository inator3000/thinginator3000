// A class card on a Thing's page whose class extends another (Light extends
// Zigbee device): each tile names its own field only, whole, with nothing
// drawn beside it about where it comes from, and the card says it once in a
// tip by the class's name. A mouse opens the tip by hovering it, a phone by a
// tap (the `chromium-touch` project: a touch screen, nothing that hovers), so
// the information is there on either.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { mount } from '@vue/test-utils'
import { cdp, page, userEvent } from 'vitest/browser'
import { afterEach, expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { AppliedClass } from '../../src/api/contracts'
import ClassBlock from '../../src/components/ClassBlock.vue'
import { provideEditMode } from '../../src/lib/editMode'
import { provideThingDrag } from '../../src/lib/thingDrag'
import { useStoredSort } from '../../src/lib/view'

const zigbee = { id: '019f0000-0000-7000-8000-0000000000c1', name: 'Zigbee device' }
const field = (n: number, name: string, value: string, from: typeof zigbee | null) => ({
  id: `019f0000-0000-7000-8000-${(200 + n).toString().padStart(12, '0')}`,
  name,
  type: 'text',
  unit: null,
  required: false,
  value,
  missing: false,
  slot: null,
  from_class: from,
})
const INHERITED = ['IEEE address', 'Firmware', 'Power source', 'Router', 'Exposes', 'Paired']
const block = {
  id: '019f0000-0000-7000-8000-0000000000b2',
  name: 'Light',
  description: null,
  fields: [
    ...INHERITED.map((name, n) => field(n, name, `value ${n}`, zigbee)),
    field(10, 'Brightness', 'Yes', null),
    field(11, 'Effects', 'Yes', null),
  ],
} as unknown as AppliedClass

/** A phone's browser: a touch screen, nothing that hovers. */
const touchScreen = matchMedia('(hover: none)').matches

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  localStorage.clear()
  document.body.innerHTML = ''
})

const settle = async () => {
  await new Promise((resolve) => setTimeout(resolve, 150))
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function open(width: number) {
  await page.viewport(width, 844)
  if (touchScreen) await cdp().send('Emulation.setPageScaleFactor', { pageScaleFactor: 1 })
  await Promise.all([
    document.fonts.load('600 13px Inter'),
    document.fonts.load('700 12.5px "JetBrains Mono"'),
  ])
  const Host = defineComponent({
    setup() {
      provideThingDrag()
      provideEditMode(ref(false))
      const sort = useStoredSort('test.class-origin.sort')
      return () => h(ClassBlock, { block, view: 'rows', sort })
    },
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
  })
  wrapper = mount(Host, { global: { plugins: [router] }, attachTo: document.body })
  await settle()
}

// A finger on the screen: CDP's touch events, which the browser turns into a
// tap. They land on the runner's window, where this page is a frame.
async function tap(element: HTMLElement) {
  const frame = window.frameElement?.getBoundingClientRect()
  const scale = frame ? frame.width / window.innerWidth : 1
  const box = element.getBoundingClientRect()
  const point = {
    x: (frame?.left ?? 0) + (box.left + box.width / 2) * scale,
    y: (frame?.top ?? 0) + (box.top + box.height / 2) * scale,
    id: 1,
  }
  await cdp().send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [point] })
  await cdp().send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
  await settle()
}

/** The text drawn on the card: text in a box of some size, and in no box of none (a 1px one that clips it). */
function drawn(root: Element): string {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  const parts: string[] = []
  const room = (element: { getBoundingClientRect(): DOMRect }) => {
    const box = element.getBoundingClientRect()
    return box.width > 1 && box.height > 1
  }
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const range = document.createRange()
    range.selectNodeContents(node)
    if (!room(range)) continue
    let element = node.parentElement
    while (element && element !== root && room(element)) element = element.parentElement
    if (element === root) parts.push(node.textContent ?? '')
  }
  return parts.join(' ')
}

it.each([390, 1280])('at %i a tile names its own field, whole, and nothing more', async (width) => {
  await open(width)
  const card = document.querySelector('.c-block')!
  const labels = [...card.querySelectorAll<HTMLElement>('.t-spec__label')]
  expect(labels.map((label) => label.textContent?.trim())).toEqual([
    ...INHERITED,
    'Brightness',
    'Effects',
  ])
  const cut = labels.filter((label) => label.scrollWidth > label.clientWidth + 1)
  expect(cut.map((label) => label.textContent)).toEqual([])
  expect(drawn(card)).not.toMatch(/Zigbee/)
})

it('says once, in a tip by the class name, which fields come from where', async () => {
  await open(390)
  const trigger = document.querySelector<HTMLElement>('[aria-label="Fields from Zigbee device"]')!
  expect(trigger).not.toBeNull()
  // By the class's name, on the title's line.
  const title = document.querySelector('.c-block .ik-card__title')!
  expect(title.contains(trigger)).toBe(true)
  if (touchScreen) await tap(trigger)
  else {
    await userEvent.hover(trigger)
    await settle()
  }
  const tip = [...document.querySelectorAll<HTMLElement>('[role="tooltip"]')].find(
    (one) => one.offsetWidth > 0,
  )
  expect(tip?.textContent?.replace(/\s+/g, ' ').trim()).toBe(
    `From Zigbee device: ${INHERITED.join(', ')}`,
  )
})
