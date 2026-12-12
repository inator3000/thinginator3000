import { flushPromises, mount } from '@vue/test-utils'
import { installModalRoutes, modalRoute } from '@inator3000/ui-kit/v2'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../../src/App.vue'

/** The app at `path` (a Settings page: the dialog over the Dashboard), its router with it. */
export async function openSettings(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<p>page</p>' } },
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push(path)
  const wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

/** The dialog opened last: a Modal over the Settings dialog is after it on the top layer. */
export function topDialog(): HTMLElement {
  const open = [...document.body.querySelectorAll<HTMLElement>('dialog[open]')]
  const found = open.at(-1)
  if (!found) throw new Error('no dialog is open')
  return found
}
