// The Thing page's header chips that answer a press: a list the Thing is in
// and the slot it fills (links to the list and to the Thing it is installed
// in), and for an editor the "not a …" chip (a button adding the class).
// Under the mouse they light up as a tag's chip in the Notes card does, with
// no ring around them: Misaka (2026-11-29) saw the slot chip framed on hover
// where a tag only lightens. The ring is the keyboard's focus alone. In
// Chromium with the kit's stylesheet and the app's.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { workspaceStore } from '../../src/api/client'
import ThingHeader from '../../src/components/ThingHeader.vue'
import ThingNotesCard from '../../src/components/ThingNotesCard.vue'
import { thing } from '../components/lists-support'

vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, tags: vi.fn().mockResolvedValue([]) } }
})

const GPU = { id: '019f0000-0000-7000-8000-0000000000c1', name: 'GPU' }
// EVA-04's GPU, in the Server's GPU slot, and not of the GPU class.
const CARD = {
  ...thing('rtx-6000'),
  status: 'owned',
  asset_label: '000-043',
  parent_id: 'p-eva04',
  path: [
    { id: 'p-kitchen', name: 'Kitchen', is_place: true },
    { id: 'p-rack', name: 'Rack', is_place: true },
    { id: 'p-eva04', name: 'EVA-04', is_place: false },
  ],
  slot: {
    accepts_classes: [GPU],
    class_id: '019f0000-0000-7000-8000-0000000000c2',
    class_name: 'Server',
    field_id: '019f0000-0000-7000-8000-0000000000c3',
    field_name: 'GPU',
    off_class: true,
  },
  tags: ['homebox'],
  notes: null,
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function open() {
  await page.viewport(1280, 800)
  // An editor: the "not a GPU" chip is a button.
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  const Page = defineComponent({
    setup: () => () =>
      h('div', { style: 'display: grid; gap: 24px; padding: 24px; max-width: 900px' }, [
        h(ThingHeader, { thing: CARD as never, lists: [{ id: 'l-0', name: 'Wishlist' }] as never }),
        h(ThingNotesCard, { thing: CARD as never }),
      ]),
  })
  wrapper = mount(Page, { global: { plugins: [router, createPinia()] }, attachTo: document.body })
  await flushPromises()
  await document.fonts.ready
}

/** The chips that answer a press in the header, by what they say. */
function headerChips() {
  const list = document.querySelector<HTMLElement>('a[aria-label="In list Wishlist"]')
  const slot = document.querySelector<HTMLElement>('a[aria-label^="Fills GPU of its Server"]')
  const off = document.querySelector<HTMLElement>('button.t-head__off')
  if (!list || !slot || !off) throw new Error('a header chip is missing')
  return { list, slot, off }
}

const chipOf = (control: HTMLElement) => control.querySelector<HTMLElement>('.ik-chip')!
// Past the chips' 0.15s fade.
const faded = () => new Promise((resolve) => setTimeout(resolve, 300))

describe("the Thing header's chips that answer a press", () => {
  it('light up under the mouse as a tag does, with no ring', async () => {
    await open()
    const tag = document.querySelector<HTMLElement>('a[aria-label="Things tagged homebox"]')!
    expect(getComputedStyle(chipOf(tag)).filter).toBe('none')
    await userEvent.hover(tag)
    await faded()
    const lit = getComputedStyle(chipOf(tag)).filter
    expect(lit, "a tag's look under the mouse").not.toBe('none')

    for (const [name, control] of Object.entries(headerChips())) {
      expect(getComputedStyle(chipOf(control)).filter, `${name} at rest`).toBe('none')
      await userEvent.hover(control)
      await faded()
      expect(getComputedStyle(chipOf(control)).filter, `${name} under the mouse`).toBe(lit)
      for (const box of [control, chipOf(control)]) {
        const style = getComputedStyle(box)
        expect(style.boxShadow, `${name}: no ring`).toBe('none')
        expect(style.outlineStyle, `${name}: no outline`).toBe('none')
      }
    }
  })

  it('keep the ring for the keyboard', async () => {
    await open()
    const { slot } = headerChips()
    for (let step = 0; step < 30 && document.activeElement !== slot; step += 1)
      await userEvent.keyboard('{Tab}')
    expect(document.activeElement).toBe(slot)
    expect(getComputedStyle(slot).outlineStyle).toBe('solid')
  })
})
