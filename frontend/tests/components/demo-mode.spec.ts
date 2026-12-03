// A public demo (THING_DEMO=1 on the server): every page says the data is
// reset on a schedule and when next, the sign-in page offers the shared
// account with one button and no sign-up, and the upload controls are off
// with a reason. With the server's demo off, none of it shows.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

type Sent = { method: string; path: string; body: unknown }
const server = vi.hoisted(() => ({
  demo: { enabled: false } as Record<string, unknown>,
  loginStatus: 200,
  sent: [] as Sent[],
}))
globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
  const request = input instanceof Request ? input : null
  const url = new URL(request ? request.url : String(input), 'http://localhost')
  const method = (request?.method ?? init?.method ?? 'GET').toUpperCase()
  const text = request ? await request.clone().text() : (init?.body as string | undefined)
  server.sent.push({ method, path: url.pathname, body: text ? JSON.parse(text) : undefined })
  if (url.pathname === '/api/demo') return Response.json(server.demo)
  if (url.pathname === '/api/auth/login') {
    if (server.loginStatus === 401) {
      return Response.json(
        { detail: { code: 'auth.invalid_credentials', message: 'Invalid username or password' } },
        { status: 401 },
      )
    }
    if (server.loginStatus !== 200) {
      return Response.json({ detail: 'Server error' }, { status: server.loginStatus })
    }
    return Response.json({ access_token: 'token', token_type: 'bearer' })
  }
  if (url.pathname === '/api/auth/me') {
    return Response.json({
      id: '019f0000-0000-7000-8000-00000000000d',
      username: 'demo',
      email: null,
      avatar_url: null,
      locale: 'en',
      is_admin: false,
      workspaces: [{ id: 'w1', name: 'Home', role: 'owner' }],
      default_workspace_id: 'w1',
    })
  }
  if (url.pathname.endsWith('/documents')) return Response.json({ items: [], limit: 50 })
  return new Response('{}', { status: 404 })
}

const ON = {
  enabled: true,
  reset_minutes: 60,
  next_reset_at: '2026-12-12T15:00:00Z',
  username: 'demo',
  password: 'thinginator3000',
}

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.resetModules()
  setActivePinia(createPinia())
  server.sent = []
  server.loginStatus = 200
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openLogin() {
  const LoginView = (await import('../../src/views/auth/LoginView.vue')).default
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<p>home page</p>' } },
      { path: '/login', component: LoginView },
      { path: '/register', component: { template: '<p>register</p>' } },
    ],
  })
  await router.push('/login')
  wrapper = mount(
    { components: { RouterView }, template: '<RouterView />' },
    { attachTo: document.body, global: { plugins: [router] } },
  )
  await flushPromises()
  return router
}

const input = (name: string) =>
  [...document.body.querySelectorAll<HTMLInputElement>('input')].find((one) =>
    one.closest('label, .ik-field')?.textContent?.includes(name),
  )
async function pressSignIn() {
  document.body
    .querySelector('form')
    ?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
  await flushPromises()
}
const signInText = () =>
  document.body.querySelector('form')?.closest('main, body')?.textContent ?? ''

describe('demo sign-in', () => {
  it('fills in nothing and says nothing of a demo while the server says it is off', async () => {
    server.demo = { enabled: false }
    await openLogin()
    expect(input('Username')?.value).toBe('')
    expect(input('Password')?.value).toBe('')
    expect(document.body.querySelector('[data-testid="demo-sign-in"]')).toBeNull()
    expect(document.body.textContent).toContain('use an invite')
    expect(document.body.textContent).not.toContain('thinginator3000')
    expect(document.body.querySelector('a[href*="zigbee2mqtt.io"]')).toBeNull()
  })

  it('comes filled in with the shared account, says so, and Sign in alone signs in', async () => {
    server.demo = ON
    const router = await openLogin()
    expect(input('Username')?.value).toBe('demo')
    expect(input('Password')?.value).toBe('thinginator3000')
    const offer = document.body.querySelector('[data-testid="demo-sign-in"]')
    expect(offer?.textContent).toContain('demo')
    expect(offer?.textContent).toContain('thinginator3000')
    expect(offer?.textContent).toContain(
      "Demo — data resets every hour; don't enter anything private. Next reset at",
    )
    expect(document.body.textContent).not.toContain('Try the demo')
    expect(document.body.textContent).not.toContain('use an invite')
    // Credits for the seed's device data and pictures, each with its link.
    const links = [...(offer?.querySelectorAll('a') ?? [])].map((one) => [
      one.textContent,
      one.getAttribute('href'),
    ])
    expect(links).toEqual([
      ['zigbee-herdsman-converters (MIT)', 'https://github.com/Koenkk/zigbee-herdsman-converters'],
      ['zigbee2mqtt.io (GPL-3.0)', 'https://www.zigbee2mqtt.io/supported-devices/'],
    ])
    // The separators are text, not decoration: copied and read out with the rest.
    expect(
      offer
        ?.querySelector('[data-testid="demo-credits"]')
        ?.textContent?.replace(/\s+/g, ' ')
        .trim(),
    ).toBe(
      'Device data: zigbee-herdsman-converters (MIT); device pictures: zigbee2mqtt.io (GPL-3.0).',
    )
    for (const link of offer?.querySelectorAll('a') ?? []) {
      expect(link.classList.contains('ik-quiet-link')).toBe(true)
    }
    await pressSignIn()
    const login = server.sent.find((one) => one.path === '/api/auth/login')
    expect(login?.body).toEqual({ username: 'demo', password: 'thinginator3000' })
    expect(router.currentRoute.value.path).toBe('/')
  })
})

describe('demo reset time', () => {
  it('says the demo is being reset when its password is refused while the seed loads', async () => {
    server.demo = ON
    server.loginStatus = 401
    const router = await openLogin()
    await pressSignIn()
    expect(signInText()).toContain('The demo is being reset; try again in a minute.')
    expect(signInText()).not.toContain('Wrong password')
    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('keeps the wrong-password line for an account typed over the shared one', async () => {
    server.demo = ON
    server.loginStatus = 401
    await openLogin()
    const password = input('Password')!
    password.value = 'something-else'
    password.dispatchEvent(new Event('input', { bubbles: true }))
    await flushPromises()
    await pressSignIn()
    expect(signInText()).not.toContain('The demo is being reset')
    expect(signInText()).toContain('Invalid username or password')
  })

  // Any other failure keeps the plain message: only the refused password means a reset.
  it.each([
    [500, 'The service is temporarily unavailable.'],
    [503, 'The service is temporarily unavailable.'],
    [429, 'Server error'],
  ])('keeps the plain failure when sign-in fails otherwise (%i)', async (status, shown) => {
    server.demo = ON
    server.loginStatus = status
    await openLogin()
    await pressSignIn()
    expect(signInText()).toContain(shown)
    expect(signInText()).not.toContain('The demo is being reset')
  })

  it('counts resets from midnight UTC and names the next one', async () => {
    const { demoBannerText, nextReset } = await import('../../src/lib/demo')
    expect(nextReset(new Date('2026-12-12T13:59:59Z'), 60).toISOString()).toBe(
      '2026-12-12T14:00:00.000Z',
    )
    expect(nextReset(new Date('2026-12-12T14:00:00Z'), 60).toISOString()).toBe(
      '2026-12-12T15:00:00.000Z',
    )
    expect(nextReset(new Date('2026-12-12T23:30:00Z'), 180).toISOString()).toBe(
      '2026-12-13T00:00:00.000Z',
    )
    const text = demoBannerText(
      { ...ON, reset_minutes: 120 },
      new Date('2026-12-12T13:10:00Z'),
      (at) => at.toISOString().slice(11, 16),
    )
    expect(text).toBe(
      "Demo — data resets every 2 hours; don't enter anything private. Next reset at 14:00.",
    )
  })
})

async function openApp() {
  const App = (await import('../../src/App.vue')).default
  const { useAuthStore } = await import('../../src/stores/auth')
  useAuthStore().applyUser({
    id: '019f0000-0000-7000-8000-00000000000d',
    username: 'demo',
    email: null,
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [{ id: 'w1', name: 'Home', role: 'owner' }],
    default_workspace_id: 'w1',
  } as never)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p class="the-page">page</p>' } }],
  })
  await router.push('/')
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
}

describe('demo notice in the frame', () => {
  it('is a line in the sidebar above the account, with its credits, and nothing over the page', async () => {
    server.demo = ON
    await openApp()
    const sidebar = document.body.querySelector('aside')
    const notice = sidebar?.querySelector('[data-testid="demo-notice"]')
    expect(notice?.textContent).toMatch(/Demo · resets hourly · next at /)
    expect(notice?.getAttribute('title')).toContain("don't enter anything private")
    // In a few words, at the kit's line size: each source and its terms in its
    // link, the source's whole name in its title.
    const credits = notice?.querySelector('[data-testid="demo-credits"]')
    expect(credits?.textContent?.replace(/\s+/g, ' ').trim()).toBe(
      'Credits: data (MIT) · pictures (GPL-3.0)',
    )
    expect(
      [...(credits?.querySelectorAll('a') ?? [])].map((one) => [
        one.getAttribute('href'),
        one.getAttribute('title'),
        one.classList.contains('ik-quiet-link'),
      ]),
    ).toEqual([
      [
        'https://github.com/Koenkk/zigbee-herdsman-converters',
        'zigbee-herdsman-converters (MIT)',
        true,
      ],
      ['https://www.zigbee2mqtt.io/supported-devices/', 'zigbee2mqtt.io (GPL-3.0)', true],
    ])
    expect(notice?.querySelector('small'), "no smaller type than the kit's line").toBeNull()
    const account = [...(sidebar?.querySelectorAll('button') ?? [])].find((one) =>
      one.textContent?.includes('demo'),
    )
    expect(account).toBeTruthy()
    expect(
      notice!.compareDocumentPosition(account!) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    const page = document.body.querySelector('.the-page')
    expect(page).toBeTruthy()
    expect(document.body.querySelectorAll('[data-testid="demo-notice"]')).toHaveLength(1)
    expect(document.body.querySelector('[data-testid="demo-banner"]')).toBeNull()
  })

  it('in a collapsed sidebar keeps only "Demo", the whole sentence in its title', async () => {
    server.demo = ON
    await openApp()
    const collapse = [...document.body.querySelectorAll<HTMLButtonElement>('aside button')].find(
      (one) => one.getAttribute('aria-label') === 'Collapse sidebar',
    )
    expect(collapse).toBeTruthy()
    collapse!.click()
    await flushPromises()
    const notice = document.body.querySelector('aside [data-testid="demo-notice"]')
    expect(notice?.textContent?.trim()).toBe('Demo')
    expect(notice?.querySelectorAll('a')).toHaveLength(0)
    expect(notice?.getAttribute('title')).toMatch(
      /^Demo — data resets every hour; don't enter anything private\. Next reset at /,
    )
  })

  it('is not there when the server says the demo is off', async () => {
    server.demo = { enabled: false }
    await openApp()
    expect(document.body.querySelector('[data-testid="demo-notice"]')).toBeNull()
    expect(
      document.body.querySelector('.ik-app__notice'),
      'no empty line in the sidebar',
    ).toBeNull()
  })
})

describe('demo uploads', () => {
  it('turns the add-a-document control off and says why', async () => {
    const { demo } = await import('../../src/lib/demo')
    const { asRole } = await import('./workspace-role')
    asRole('owner')
    demo.value = ON
    const ThingDocuments = (await import('../../src/components/ThingDocuments.vue')).default
    wrapper = mount(ThingDocuments, {
      props: { thingId: '019f0000-0000-7000-8000-0000000000b1' },
      attachTo: document.body,
    })
    await flushPromises()
    expect(document.body.textContent).toContain('Uploads are off in the demo.')
    const add = document.body.querySelector<HTMLButtonElement>(
      'button[aria-label^="Add a document"]',
    )
    expect(add?.disabled).toBe(true)
  })
})
