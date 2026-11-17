// On a phone a Thing pressed, held about a second and dragged into a scroll
// stayed lit afterwards (Misaka: the dashboard's first warranty row): a touch
// screen keeps `:hover` on the element a finger last pressed, so a highlight
// drawn on bare `:hover` sticks. With no pointer that hovers (the
// `chromium-touch` project, a phone's context at 390px) a tile's frame stays
// as it was; a mouse (the plain Chromium) still lights it. And a press the browser turns into a scroll
// (its pointercancel) does not go on to pick the tile the finger was on.
import '@inator/ui-kit/style/core.css'
import { Card, CardContent, useRowSelection, useSelectionMode } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { defineComponent, h, ref, type Ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingSummary } from '../../src/api/contracts'
import ThingTile from '../../src/components/ThingTile.vue'

const thing = (id: string) =>
  ({
    id,
    name: 'Kettle',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    tags: [],
    path: [],
    children_count: 0,
    descendants_count: 0,
    cover: null,
  }) as unknown as ThingSummary

let wrapper: ReturnType<typeof mount> | undefined

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  await userEvent.unhover(document.body)
})

/** A phone's browser: a touch screen, nothing that hovers. */
const touchScreen = matchMedia('(hover: none)').matches

const router = () =>
  createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })

/** Two tiles in a card, as the Things card view and the dashboard show them;
 * wired for a long press to pick as the Things view wires them. */
async function tiles() {
  const items = ref([
    thing('019f0000-0000-7000-8000-000000000101'),
    thing('019f0000-0000-7000-8000-000000000102'),
  ])
  let selecting: Ref<boolean> = ref(false)
  const Host = defineComponent(() => {
    const sel = useRowSelection(items, items)
    const mode = useSelectionMode(sel, ref(true), () => {})
    selecting = mode.selecting
    return () =>
      h(Card, null, () =>
        h(CardContent, null, () =>
          h(
            'div',
            { style: 'display: flex; gap: 16px' },
            items.value.map((t) =>
              h(
                'div',
                { style: 'width: 170px' },
                h(ThingTile, {
                  thing: t,
                  pickable: true,
                  onHold: () => mode.press(t),
                  onRelease: mode.unpress,
                }),
              ),
            ),
          ),
        ),
      )
  })
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router()] } })
  await flushPromises()
  const els = [...wrapper.element.querySelectorAll<HTMLElement>('.t-tile')]
  expect(els).toHaveLength(2)
  return { els, selecting: () => selecting.value }
}

const frame = (el: HTMLElement) => getComputedStyle(el).borderTopColor
const settle = () => new Promise((resolve) => setTimeout(resolve, 250))

describe('a tile', () => {
  it.runIf(touchScreen)('is not lit by the :hover a finger leaves behind', async () => {
    await page.viewport(390, 800)
    const { els } = await tiles()
    const rest = frame(els[0])
    await userEvent.hover(els[0])
    await settle()
    expect(els[0].matches(':hover'), 'the browser holds :hover on the tile').toBe(true)
    expect(frame(els[0])).toBe(rest)
  })

  it.runIf(!touchScreen)('is lit under a mouse', async () => {
    await page.viewport(390, 800)
    expect(matchMedia('(hover: hover) and (pointer: fine)').matches).toBe(true)
    const { els } = await tiles()
    const rest = frame(els[0])
    await userEvent.hover(els[0])
    await settle()
    expect(frame(els[0])).not.toBe(rest)
  })

  it.runIf(touchScreen)('is not picked by a press that turned into a scroll', async () => {
    await page.viewport(390, 800)
    const { els, selecting } = await tiles()
    const finger = { pointerId: 7, pointerType: 'touch', isPrimary: true, bubbles: true }
    els[0].dispatchEvent(new PointerEvent('pointerdown', finger))
    els[0].dispatchEvent(new PointerEvent('pointercancel', finger))
    await new Promise((resolve) => setTimeout(resolve, 700))
    expect(selecting(), 'the cancelled press picks nothing').toBe(false)
    // The same press held, not cancelled, does pick: the wiring is live.
    els[1].dispatchEvent(new PointerEvent('pointerdown', finger))
    await new Promise((resolve) => setTimeout(resolve, 700))
    expect(selecting()).toBe(true)
    els[1].dispatchEvent(new PointerEvent('pointerup', finger))
  })
})
