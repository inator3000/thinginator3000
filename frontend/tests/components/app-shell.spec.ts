// The signed-in frame: every section is a link to its page, the open section is
// the current one (a Thing's own page is under Things), and an address the app
// does not know offers the way home.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../../src/App.vue'
import type { User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.unstubAllGlobals()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

function signIn() {
  setActivePinia(createPinia())
  // The shell's version footer asks the server too; nothing else is mocked here.
  vi.stubGlobal('fetch', async () => new Response(null, { status: 404 }))
  useAuthStore().applyUser({
    id: '019f0000-0000-7000-8000-00000000000a',
    username: 'x',
    email: null,
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [],
    default_workspace_id: null,
  } as unknown as User)
}

const page = { template: '<p>page</p>' }

async function openAt(path: string) {
  signIn()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: ['/', '/things', '/things/:id', '/places', '/classes', '/settings'].map((one) => ({
      path: one,
      component: page,
    })),
  })
  await router.push(path)
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return router
}

const navLinks = () => [...document.body.querySelectorAll<HTMLAnchorElement>('nav a[href]')]
const current = () =>
  navLinks()
    .filter((link) => link.getAttribute('aria-current') === 'page')
    .map((link) => link.textContent?.trim())

describe('the app frame', () => {
  it('links every section to its page', async () => {
    await openAt('/')
    const links = new Map(
      navLinks().map((link) => [link.textContent?.trim(), link.getAttribute('href')]),
    )
    expect(Object.fromEntries(links)).toEqual({
      Dashboard: '/',
      Things: '/things',
      Places: '/places',
      Classes: '/classes',
      Settings: '/settings',
    })
  })

  it("marks the open section, a Thing's page under Things", async () => {
    const router = await openAt('/things/019f0000-0000-7000-8000-000000000001')
    expect(current()).toEqual(['Things'])

    await router.push('/places')
    await flushPromises()
    expect(current()).toEqual(['Places'])
  })

  it('follows a section link', async () => {
    const router = await openAt('/')
    navLinks()
      .find((link) => link.textContent?.trim() === 'Classes')
      ?.click()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/classes')
  })

  it('offers the way home on an address the app does not know', async () => {
    signIn()
    // The app's own routes, in memory: the address bar and the session check stay out.
    const { router: app } = await import('../../src/router')
    const router = createRouter({ history: createMemoryHistory(), routes: app.options.routes })
    await router.push('/no/such/page')
    wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
    await flushPromises()
    expect(document.body.textContent).toContain('Page not found')
    // The page's own way home, not the nav's Dashboard or the wordmark.
    const home = [...document.body.querySelectorAll<HTMLAnchorElement>('a[href]')].find(
      (link) => !link.closest('nav') && link.textContent?.trim() === 'Dashboard',
    )
    expect(home?.getAttribute('href')).toBe('/')
    expect(router.currentRoute.value.path).toBe('/no/such/page')
  })
})
