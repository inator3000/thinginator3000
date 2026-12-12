// The class editor's Name template field, in Chromium at a desktop and a phone
// width: the input is as wide as the Name input above it, a long example name
// wraps inside the card instead of widening the page, and the token list a `{`
// opens lies right under the input, as wide as it.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  getClass: vi.fn(),
  classes: vi.fn(async () => ({ items: [] })),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false, total: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'

const HDD = '019f0000-0000-7000-8000-0000000000c7'
const LONG = 'Extraordinarilylongfieldnamewithoutanyspacesatall'
const field = (n: number, name: string, type: string, unit: string | null = null) => ({
  id: `019f0000-0000-7000-8000-0000000000f${n}`,
  name,
  type,
  unit,
  required: false,
  min: 0,
  max: null,
  accepts_classes: [],
  default: null,
  follows: null,
  values_count: 0,
  slotted_count: 0,
})

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function open() {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.getClass.mockResolvedValue({
    id: HDD,
    name: 'Hard disk drive for the network storage box',
    description: null,
    name_template: `{class} {maker} {model} {Capacity} {${LONG}}`,
    name_template_unknown: [],
    fields: [field(1, 'Capacity', 'number', 'TB'), field(2, LONG, 'text')],
    things_count: 0,
    created_at: '2026-11-29T10:00:00Z',
    updated_at: '2026-11-29T10:00:00Z',
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { render: () => h('p') } },
    ],
  })
  await router.push(`/classes/${HDD}`)
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const box = (element: Element | null | undefined) => {
  if (!element) throw new Error('not on the page')
  return element.getBoundingClientRect()
}

describe.each([1280, 390])('the Name template field, %ipx wide', (width) => {
  it('lines up with Name, wraps its example in the card, opens its tokens under itself', async () => {
    await page.viewport(width, 900)
    await open()
    const template = document.querySelector('[data-testid="name-template"] .ik-control')
    const name = document
      .querySelector('input[placeholder^="Server, Phone"]')
      ?.closest('.ik-control')
    expect(Math.abs(box(template).width - box(name).width)).toBeLessThan(1)
    expect(Math.abs(box(template).left - box(name).left)).toBeLessThan(1)

    const preview = document.querySelector('[data-testid="template-preview"]')
    const card = preview?.closest('.ik-card')
    expect(box(preview).right).toBeLessThanOrEqual(box(card).right)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)

    const input = document.querySelector<HTMLInputElement>('[data-testid="name-template"] input')!
    await userEvent.click(input)
    await userEvent.keyboard('{End} {{')
    await flushPromises()
    const list = document.querySelector('[data-testid="name-template"] [role="listbox"]')
    expect(list?.querySelectorAll('[role="option"]').length).toBe(6)
    const panel = list?.closest('.t-template__panel')
    expect(Math.abs(box(panel).width - box(template).width)).toBeLessThan(1)
    expect(Math.abs(box(panel).left - box(template).left)).toBeLessThan(1)
    expect(box(panel).top).toBeGreaterThanOrEqual(box(template).bottom - 1)
  })
})
