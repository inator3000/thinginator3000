// New workspace: once it is made, a second press opens it, never makes another.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  createWorkspace: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import NewWorkspaceModal from '../../src/components/NewWorkspaceModal.vue'
import { useAuthStore } from '../../src/stores/auth'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

it('made, but the account could not be read again: pressed once more it opens the one made', async () => {
  api.createWorkspace.mockResolvedValue({ id: 'w2', name: 'Shed' })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  const pinia = createPinia()
  setActivePinia(pinia)
  const refreshMe = vi
    .fn()
    .mockRejectedValueOnce(new TypeError('Failed to fetch'))
    .mockResolvedValue({})
  useAuthStore().refreshMe = refreshMe as never
  const setActive = vi.fn()
  useAuthStore().setActiveWorkspace = setActive as never
  wrapper = mount(NewWorkspaceModal, {
    props: { show: false },
    global: { plugins: [router, pinia] },
    attachTo: document.body,
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
  const name = document.querySelector<HTMLInputElement>('input[aria-label="Name"]')!
  name.value = 'Shed'
  name.dispatchEvent(new Event('input'))
  await flushPromises()
  const send = async () => {
    name.form!.dispatchEvent(new Event('submit', { cancelable: true }))
    await flushPromises()
  }
  await send()
  const said = document.querySelector('dialog')?.textContent
  await send()
  expect(api.createWorkspace).toHaveBeenCalledTimes(1)
  expect(said).toContain('Shed was created')
  expect(setActive).toHaveBeenCalledWith('w2')
})
