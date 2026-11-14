// Save on the class editor with a field it refuses further down the page: the
// first marked field comes into view, its error with it, and takes focus, so
// Save never looks as if it did nothing. And how slots work is behind an ⓘ
// beside Fields, not a long notice beside the form.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  getClass: vi.fn(),
  classes: vi.fn(async () => ({ items: [] })),
  updateClass: vi.fn(),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false, total: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'

const SERVER = '019f0000-0000-7000-8000-0000000000c1'
const field = (n: number, name: string) => ({
  id: `019f0000-0000-7000-8000-0000000000f${n}`,
  name,
  type: 'text',
  unit: null,
  required: false,
  min: 0,
  max: null,
  accepts_classes: [],
  values_count: 0,
  slotted_count: 0,
})
const server = {
  id: SERVER,
  name: 'Server',
  description: null,
  fields: [field(1, 'Hostname'), field(2, 'Rack units'), field(3, 'Form factor')],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openEditor() {
  api.getClass.mockResolvedValue(server)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${SERVER}`)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const input = (label: string) =>
  document.body.querySelector<HTMLInputElement>(`input[aria-label="${label}"]`)!

async function type(target: HTMLInputElement, value: string) {
  target.value = value
  target.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function press(name: string) {
  const button = [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === name,
  )
  if (!button) throw new Error(`no ${name} button`)
  button.click()
  await flushPromises()
}

describe('Save changes with a refused field', () => {
  it('scrolls to the first marked field and focuses it, its error shown', async () => {
    const scrolled: Element[] = []
    vi.spyOn(HTMLElement.prototype, 'scrollIntoView').mockImplementation(function (
      this: HTMLElement,
    ) {
      scrolled.push(this)
    })
    await openEditor()
    // The third field, the lowest on the page, loses its name; the second too.
    await type(input('Field 3 name'), '')
    await type(input('Field 2 name'), '')

    await press('Save changes')

    expect(api.updateClass).not.toHaveBeenCalled()
    const marked = document.body.querySelector('.ik-field--invalid')!
    expect(marked.contains(input('Field 2 name'))).toBe(true)
    expect(scrolled).toEqual([marked])
    expect(document.activeElement).toBe(input('Field 2 name'))
    expect(marked.querySelector('[role="alert"]')?.textContent?.trim()).toBeTruthy()
  })

  it('saves as before when nothing is refused', async () => {
    api.updateClass.mockResolvedValue(server)
    await openEditor()
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')
    expect(api.updateClass).toHaveBeenCalledOnce()
  })
})

describe('how slots work', () => {
  it('is a tip beside Fields, not a notice beside the form', async () => {
    await openEditor()
    // Nowhere on the page but in the tip.
    const page = document.body.cloneNode(true) as HTMLElement
    for (const tip of page.querySelectorAll('[role="tooltip"]')) tip.remove()
    expect(page.textContent).not.toContain('draw placeholders')
    const about = document.body.querySelector<HTMLElement>('[aria-label="About fields"]')
    expect(about?.closest('.ik-card__header')?.textContent).toContain('Fields')
    about!.focus()
    about!.click()
    await flushPromises()
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toContain(
      'Only required slots draw placeholders',
    )
  })
})
