// A tag on a Thing's page opens Things filtered by it: the address names the
// tag (it can be shared), the list asks for that tag, and the filter shows it.
// The Filters panel stays closed (on a phone it is a sheet over the results
// the tag was for); the Filters button counts the tag, and opens the panel
// on it.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  lists: vi.fn(),
  // The workspace's default search, as a workspace starts with it.
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { Thing } from '../../src/api/contracts'
import ThingNotesCard from '../../src/components/ThingNotesCard.vue'
import { provideEditMode } from '../../src/lib/editMode'
import ThingsView from '../../src/views/things/ThingsView.vue'

const kettle = {
  id: '019f0000-0000-7000-8000-0000000000c1',
  name: 'Kettle',
  notes: 'Descale monthly',
  tags: ['Kitchen', 'Б/у'],
} as unknown as Thing

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  api.listThings.mockResolvedValue({
    items: [],
    next_cursor: null,
    has_more: false,
    total: 0,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([{ name: 'Kitchen' }, { name: 'Б/у' }])
  api.builtinClasses.mockResolvedValue({ items: [] })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openThing(edit: boolean) {
  const Page = defineComponent({
    setup() {
      provideEditMode(ref(edit))
      return () => h(ThingNotesCard, { thing: kettle })
    },
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: Page },
    ],
  })
  await router.push(`/things/${kettle.id}`)
  wrapper = mount(
    { template: '<router-view />' },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
  return router
}

const tagLink = (name: string) =>
  document.body.querySelector<HTMLElement>(`a[aria-label="Things tagged ${name}"]`)

describe('a tag on the Thing page', () => {
  it('opens Things filtered by that tag', async () => {
    const router = await openThing(false)

    tagLink('Б/у')?.click()
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/things')
    expect(api.listThings).toHaveBeenCalled()
    // The link's tag is the query's tag:, where the field shows it.
    expect(api.listThings.mock.calls.at(-1)?.[0]).toMatchObject({
      q: 'tag:Б/у',
    })
    expect(
      document.body.querySelector<HTMLInputElement>('input[aria-label="Search things"]')?.value,
    ).toBe('tag:Б/у')
    // The panel does not open by itself; the Filters button counts the tag.
    const toggle = document.body.querySelector<HTMLButtonElement>('.ik-filter-toolbar__button')
    expect(toggle?.getAttribute('aria-expanded')).toBe('false')
    expect(toggle?.querySelector('.ik-filter-toolbar__count')?.textContent?.trim()).toBe('1')
    // Opened from the button, it shows the tag picked, where it can be cleared.
    toggle?.click()
    await flushPromises()
    expect(toggle?.getAttribute('aria-expanded')).toBe('true')
    const filter = wrapper
      ?.findAllComponents({ name: 'ComboBox' })
      .find((node) => node.find('input').attributes('aria-label') === 'Tag')
    expect(filter?.props('modelValue')).toBe('Б/у')
  })

  it('is a link to share, in edit mode as well', async () => {
    await openThing(true)
    expect(tagLink('Kitchen')?.getAttribute('href')).toBe('/things?tag=Kitchen')
  })
})
