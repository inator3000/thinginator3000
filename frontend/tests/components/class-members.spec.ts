// A class editor's "Things with this class" card lists some of them; its
// header's "N things" opens Things searched by the class (`class:<name>`),
// and a list cut short ends with "Show all N →", which goes there too.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const PC = '019f0000-0000-7000-8000-0000000000c1'
const thing = (n: number) => ({
  id: `019f0000-0000-7000-8000-0000000001${String(n).padStart(2, '0')}`,
  name: `PC ${n}`,
  is_place: false,
  cover: null,
  missing_required: [],
})

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the built-in classes' custom fields.
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  getClass: vi.fn(),
  classes: vi.fn(async () => ({ items: [] })),
  listThings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import { inWorkspaceAs } from './workspace-role'

inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined
let router: Router
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(total: number, shown: number) {
  api.getClass.mockResolvedValue({
    id: PC,
    name: 'Desktop PC',
    description: null,
    fields: [],
    things_count: total,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
  })
  api.listThings.mockResolvedValue({
    items: Array.from({ length: shown }, (_, index) => thing(index + 1)),
    next_cursor: null,
    has_more: shown < total,
    total,
  })
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${PC}`)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const card = () =>
  [...document.body.querySelectorAll<HTMLElement>('.ik-card')].find((node) =>
    node.textContent?.includes('Things with this class'),
  )
const link = (text: string) =>
  [...(card()?.querySelectorAll<HTMLAnchorElement>('a') ?? [])].find(
    (node) => node.textContent?.replace(/\s+/g, ' ').trim() === text,
  )
const thingsOfTheClass = { path: '/things', query: { q: 'class:desktop_pc' } }

async function follow(node: HTMLElement | undefined) {
  if (!node) throw new Error('no such link')
  node.click()
  await flushPromises()
  const { path, query } = router.currentRoute.value
  return { path, query }
}

describe('the things of a class', () => {
  it('names their number in the header as a link to Things searched by the class', async () => {
    await open(30, 12)
    const head = card()?.querySelector('.ik-card__header')
    const count = [...(head?.querySelectorAll<HTMLAnchorElement>('a') ?? [])].find(
      (node) => node.textContent?.trim() === '30 things',
    )
    expect(count).toBeDefined()
    expect(await follow(count)).toEqual(thingsOfTheClass)
  })

  it('ends a list cut short with "Show all N →", to the same search', async () => {
    await open(30, 12)
    expect(card()?.querySelectorAll('.ik-row')).toHaveLength(13)
    const all = link('Show all 30 →')
    expect(all).toBeDefined()
    expect(await follow(all)).toEqual(thingsOfTheClass)
  })

  it('has no "Show all" while the list shows every one', async () => {
    await open(3, 3)
    expect(link('3 things')).toBeDefined()
    expect(card()?.textContent).not.toContain('Show all')
  })

  it('says "1 thing" for one, and links nothing while there is none', async () => {
    await open(1, 1)
    expect(link('1 thing')).toBeDefined()
    wrapper?.unmount()
    await open(0, 0)
    expect(card()?.querySelector('a')).toBeNull()
    expect(card()?.textContent).toContain('No thing has this class yet')
  })
})
