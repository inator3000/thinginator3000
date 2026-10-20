// The Places list says how much each place holds: the direct things, then the
// total at any depth when there is more below.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({ placeTree: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import PlacesView from '../../src/views/places/PlacesView.vue'

const node = (
  id: string,
  name: string,
  children: number,
  descendants: number,
  parent?: string,
) => ({
  id: `019f0000-0000-7000-8000-0000000000${id}`,
  parent_id: parent ? `019f0000-0000-7000-8000-0000000000${parent}` : null,
  name,
  children_count: children,
  descendants_count: descendants,
  cover: null,
})

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function rowTexts() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: PlacesView }],
  })
  await router.push('/places')
  wrapper = mount(
    {
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return [...document.body.querySelectorAll('.t-place-row')].map((row) =>
    row.textContent?.replace(/\s+/g, ' ').trim(),
  )
}

describe('the Places list counts', () => {
  it('reads the nested total as "incl. nested", and only when there is more below', async () => {
    api.placeTree.mockResolvedValue({
      items: [
        node('a1', 'Garage', 8, 101),
        node('a2', 'Shelf', 3, 3, 'a1'),
        node('a3', 'Box', 0, 0, 'a1'),
      ],
    })
    const rows = await rowTexts()
    expect(rows).toHaveLength(3)
    expect(rows[0]).toMatch(/Garage\s*8 inside · 101 incl\. nested$/)
    expect(rows[1]).toMatch(/Shelf\s*3 inside$/)
    expect(rows[2]).toMatch(/Box\s*empty$/)
    expect(document.body.textContent).not.toContain('in all')
  })
})
