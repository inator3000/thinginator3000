// A class's editor for a viewer of the workspace, in Chromium (happy-dom does
// not carry a fieldset's `disabled` to the controls in it): every input of the
// form is shut, there is no Save, and the ⓘ beside Fields still opens, so the
// viewer can read how slots work.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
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

const SERVER = '019f0000-0000-7000-8000-0000000000c1'
const field = (n: number, name: string, type: string) => ({
  id: `019f0000-0000-7000-8000-0000000000f${n}`,
  name,
  type,
  unit: null,
  required: false,
  min: 0,
  max: type === 'item' ? 4 : null,
  accepts_classes: [],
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

async function open(role: 'owner' | 'viewer', id: string = SERVER) {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
  api.getClass.mockResolvedValue({
    id: SERVER,
    name: 'Server',
    description: 'A rack server',
    fields: [field(1, 'Hostname', 'text'), field(2, 'RAM', 'item')],
    things_count: 0,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { render: () => h('p') } },
    ],
  })
  await router.push(`/classes/${id}`)
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

/** What could change the class in the form's column: inputs, selects, steppers, switches.
 * Not the cards' headers, where the ⓘ tips are. */
const controls = () =>
  [
    ...document.querySelectorAll<HTMLElement>(
      '.t-cols > :first-child :is(input, textarea, select, button, [role="switch"], [role="combobox"])',
    ),
  ].filter((node) => !node.closest('.ik-card__header'))

describe('the class editor of a viewer', () => {
  it('shuts every input of the form and offers no Save', async () => {
    await open('viewer')
    const inputs = controls()
    expect(inputs.length).toBeGreaterThan(3)
    expect(
      inputs.filter((node) => !node.matches(':disabled')).map((node) => node.outerHTML),
    ).toEqual([])
    expect(document.body.textContent).not.toContain('Save changes')
  })

  it('still opens the ⓘ beside Fields', async () => {
    await open('viewer')
    const about = document.querySelector<HTMLElement>('[aria-label="About fields"]')!
    expect(about.matches(':disabled')).toBe(false)
    about.click()
    await flushPromises()
    await expect
      .poll(() => document.querySelector('[role="tooltip"]')?.textContent ?? '')
      .toContain('Only required slots draw placeholders')
  })

  it('offers no template to start from on a new class opened by its address', async () => {
    await open('viewer', 'new')
    expect(document.body.textContent).not.toContain('Start from')
    expect(
      controls()
        .filter((node) => !node.matches(':disabled'))
        .map((node) => node.outerHTML),
    ).toEqual([])
  })

  it('leaves an owner’s inputs open', async () => {
    await open('owner')
    // Its text inputs open (a stepper at its end is shut for anyone).
    const texts = controls().filter((node) =>
      node.matches('input[type="text"], input:not([type]), textarea'),
    )
    expect(texts.length).toBeGreaterThan(2)
    expect(texts.every((node) => !node.matches(':disabled'))).toBe(true)
  })

  it('offers an owner the templates on a new class', async () => {
    await open('owner', 'new')
    expect(document.body.textContent).toContain('Start from')
  })
})
