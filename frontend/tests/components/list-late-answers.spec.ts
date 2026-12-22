// A list's page and answers that come late: a list opened after another shows
// its own, and quick moves reach the server one at a time, the last one last.
import { ApiError } from '@inator3000/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getList: vi.fn(),
  listItems: vi.fn(),
  reorderList: vi.fn(),
  updateList: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(),
  listReservations: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ListView from '../../src/views/lists/ListView.vue'
import { item, WISHLIST } from './lists-support'

const later = <T>() => {
  let done = (_: T) => {}
  let fail = (_: unknown) => {}
  const p = new Promise<T>((yes, no) => {
    done = yes
    fail = no
  })
  return { p, done, fail }
}
let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  } as never)
  for (const one of [api.classes, api.builtinClasses, api.listReservations])
    one.mockResolvedValue({ items: [] })
  api.settings.mockResolvedValue({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
    default_classes: [],
  })
  api.reorderList.mockReset()
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})
async function open(at: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lists/:id', component: ListView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push(at)
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
  return router
}
const shown = () =>
  [...document.querySelectorAll('.t-tree__label')].map((one) => one.textContent?.trim())
const press = async (name: string, way: 'up' | 'down') => {
  const row = [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')].find(
    (one) => one.querySelector('.t-tree__label')?.textContent?.trim() === name,
  )!
  const button = [...row.querySelectorAll<HTMLButtonElement>('button')].find((one) =>
    new RegExp(`move.*${way}|${way}`, 'i').test(one.getAttribute('aria-label') ?? one.title),
  )
  expect(button, `${name} ${way}`).toBeTruthy()
  button!.click()
  await flushPromises()
}
const names = (call: unknown[]) =>
  (call[1] as string[]).map(
    (id) =>
      [item('Lens', 0), item('Amp', 1), item('Tripod', 2)].find((one) => one.thing.id === id)?.thing
        .name,
  )

it('a list opened after another shows its own name and things when the first answers late', async () => {
  const slow = later<unknown>()
  const other = { ...WISHLIST, id: 'l-two', name: 'Second' }
  api.getList.mockImplementation((id: string) =>
    id === 'l-wish' ? slow.p : Promise.resolve(other),
  )
  api.listItems.mockResolvedValue({ items: [item('Lens', 0)] })
  const router = await open('/lists/l-wish')
  await router.push('/lists/l-two')
  await flushPromises()
  slow.done(WISHLIST)
  await flushPromises()
  expect(document.querySelector('h1')?.textContent?.trim()).toBe('Second')
})
it('a list on the way to the next does not stay under the next one’s address', async () => {
  const slow = later<unknown>()
  api.getList.mockImplementation((id: string) =>
    id === 'l-wish' ? Promise.resolve(WISHLIST) : slow.p,
  )
  api.listItems.mockResolvedValue({ items: [item('Lens', 0)] })
  const router = await open('/lists/l-wish')
  expect(shown()).toEqual(['Lens'])
  await router.push('/lists/l-two')
  await flushPromises()
  expect(document.body.textContent).not.toContain(WISHLIST.name)
})
it('two quick moves are sent one after the other, the last order last', async () => {
  const slow = later<unknown>()
  api.getList.mockResolvedValue(WISHLIST)
  api.listItems.mockResolvedValue({ items: [item('Lens', 0), item('Amp', 1), item('Tripod', 2)] })
  api.reorderList.mockReturnValueOnce(slow.p).mockResolvedValue({})
  await open('/lists/l-wish')
  await press('Lens', 'down')
  await press('Lens', 'down')
  expect(shown()).toEqual(['Amp', 'Tripod', 'Lens'])
  expect(api.reorderList).toHaveBeenCalledTimes(1)
  slow.done({})
  await flushPromises()
  expect(api.reorderList.mock.calls.map(names)).toEqual([
    ['Amp', 'Lens', 'Tripod'],
    ['Amp', 'Tripod', 'Lens'],
  ])
})
it('a move that could not be saved goes back to the order the server has, with those after it', async () => {
  const slow = later<unknown>()
  api.getList.mockResolvedValue(WISHLIST)
  api.listItems.mockResolvedValue({ items: [item('Lens', 0), item('Amp', 1), item('Tripod', 2)] })
  api.reorderList.mockReturnValueOnce(slow.p)
  await open('/lists/l-wish')
  await press('Lens', 'down')
  await press('Lens', 'down')
  slow.fail(new ApiError(new Response(null, { status: 500 }), 'No', {}, 'PUT'))
  await flushPromises()
  expect(shown()).toEqual(['Lens', 'Amp', 'Tripod'])
  expect(api.reorderList).toHaveBeenCalledTimes(1)
})
