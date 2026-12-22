// The signed-in frame: every section is a link to its page, the open section is
// the current one (a Thing's own page is under Things), and an address the app
// does not know offers the way home. Settings is a dialog over the page, and
// the account menu holds the workspaces with "Manage workspaces" under them;
// a new workspace is made from the Settings switcher. Sign out stands apart.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'

// The API client binds the fetch it finds when it loads: Settings' pages ask the
// server too, and nothing here answers them unless a test says what (`network`).
const network = vi.hoisted(() => {
  const state = {
    answer: async (_input: unknown): Promise<Response> => new Response(null, { status: 404 }),
  }
  globalThis.fetch = async (input: unknown) => state.answer(input)
  return state
})
import { createMemoryHistory, createRouter, onBeforeRouteLeave } from 'vue-router'
import {
  AppScaffold,
  installModalRoutes,
  modalRoute,
  navIcons,
  type GlobalSearchSource,
} from '@inator3000/ui-kit/v2'
import App from '../../src/App.vue'
import { api, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.unstubAllGlobals()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

type Workspace = { id: string; name: string; role: string; avatar?: string | null }

function signIn(workspaces: Workspace[] = []) {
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
    workspaces,
    default_workspace_id: workspaces[0]?.id ?? null,
  } as unknown as User)
}

// Counts its mounts: in another workspace the page loads its data again.
let pageMounts = 0
const page = {
  template: '<p>page</p>',
  setup() {
    pageMounts += 1
  },
}

// A page with unsaved edits whose leave question was answered "Keep editing".
const kept = {
  template: '<p>editing</p>',
  setup() {
    onBeforeRouteLeave(() => false)
  },
}

async function openAt(path: string, workspaces: Workspace[] = []) {
  signIn(workspaces)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      ...['/', '/things', '/things/:id', '/maintenance', '/classes'].map((one) => ({
        path: one,
        component: page,
      })),
      { path: '/classes/new', component: kept },
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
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
      Lists: '/lists',
      Maintenance: '/maintenance',
      Labels: '/labels',
      Classes: '/classes',
      Tags: '/tags',
    })
  })

  it('says once, under the version, where its source and its licences are', async () => {
    await openAt('/')
    const link = (name: string) =>
      [...document.querySelectorAll<HTMLAnchorElement>('.ik-app__sidebar a')]
        .filter((one) => one.textContent?.trim() === name)
        .map((one) => one.getAttribute('href'))
    expect(link('source')).toEqual(['https://github.com/inator3000/thinginator3000'])
    expect(link('licences')).toEqual(['/third-party-licenses.txt'])
  })

  // "/" finds the app's pages by name: the sidebar's, Settings, and
  // Preferences, a section of Settings rather than of the sidebar.
  it('lets "/" find Preferences, opening its section of Settings', async () => {
    await openAt('/')
    const sources = wrapper!.findComponent(AppScaffold).props('search') as GlobalSearchSource[]
    const signal = new AbortController().signal
    // The server's providers are not answered here; the pages need no request.
    const hits = (
      await Promise.allSettled(
        sources.map((source) => source.search('pref', { signal, scope: null })),
      )
    ).flatMap((one) => (one.status === 'fulfilled' ? one.value.flatMap((group) => group.hits) : []))
    expect(hits.map((hit) => [hit.title, hit.url])).toContainEqual([
      'Preferences',
      '/settings/preferences',
    ])
  })

  it("shows how much maintenance is overdue on its section's badge", async () => {
    signIn([{ id: 'w1', name: 'Home', role: 'owner' }])
    const summary = vi
      .spyOn(api, 'maintenanceSummary')
      .mockResolvedValue({ overdue: 4, due_soon: 0, today: '2026-11-02' })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: page }],
    })
    await router.push('/')
    wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
    await flushPromises()
    expect(summary).toHaveBeenCalled()
    const maintenance = navLinks().find((link) => link.getAttribute('href') === '/maintenance')
    expect(maintenance?.textContent).toContain('4')
  })

  it('draws every section with its own icon', async () => {
    await openAt('/')
    const drawings = navLinks().map((link) => link.querySelector('svg')?.innerHTML ?? '')
    expect(drawings.every(Boolean)).toBe(true)
    expect(new Set(drawings).size).toBe(drawings.length)
  })

  // Lucide's shapes for Classes (the kinds of things): the kit's
  // `classes` glyph, not the tags a money category draws.
  it("draws Classes as the kit's shapes, not a category's tags", async () => {
    await openAt('/')
    const drawn = (link?: Element) => link?.querySelector('svg')?.innerHTML ?? ''
    const own = (icon: typeof navIcons.classes) => mount(icon).element.innerHTML
    const classes = drawn(navLinks().find((link) => link.getAttribute('href') === '/classes'))
    expect(classes).toBe(own(navIcons.classes))
    expect(classes).not.toBe(own(navIcons.categories))
  })

  it("marks the open section, a Thing's page under Things", async () => {
    const router = await openAt('/things/019f0000-0000-7000-8000-000000000001')
    expect(current()).toEqual(['Things'])

    await router.push('/maintenance')
    await flushPromises()
    expect(current()).toEqual(['Maintenance'])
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

  describe('the account menu', () => {
    const home = { id: '019f0000-0000-7000-8000-0000000000a1', name: 'Home', role: 'owner' }
    const office = { id: '019f0000-0000-7000-8000-0000000000a2', name: 'Office', role: 'editor' }
    const block = () =>
      document.body.querySelector<HTMLButtonElement>('[aria-haspopup="menu"][aria-expanded]')
    const items = () => [
      ...document.body.querySelectorAll<HTMLElement>('[role="menuitem"], [role="menuitemradio"]'),
    ]

    it('names the active workspace and the user, and holds Settings and Sign out', async () => {
      await openAt('/', [home, office])
      expect(block()?.textContent).toContain('Home')
      expect(block()?.textContent).toContain('x')
      block()?.click()
      await flushPromises()
      const settings = items().find((item) => item.textContent?.trim() === 'Settings')
      expect(settings?.closest('a')?.getAttribute('href')).toBe('/settings')
      expect(items().some((item) => item.textContent?.trim() === 'Sign out')).toBe(true)
    })

    // The chosen workspace is kept for the tab: each test starts in the default one.
    afterEach(() => {
      vi.restoreAllMocks()
      sessionStorage.clear()
      localStorage.clear()
    })

    it('switches the workspace in place and starts over on the Dashboard', async () => {
      const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
      const router = await openAt('/things', [home, office])
      block()?.click()
      await flushPromises()
      const radios = items().filter((item) => item.getAttribute('role') === 'menuitemradio')
      // Each row leads with the workspace's initial, then its name.
      const rows = radios.map((item) => [
        item.textContent?.trim().slice(1),
        item.getAttribute('aria-checked'),
      ])
      expect(rows).toEqual([
        ['Home', 'true'],
        ['Office', 'false'],
      ])
      const mounts = pageMounts
      radios[1]?.click()
      await flushPromises()
      expect(useAuthStore().activeWorkspaceId).toBe(office.id)
      expect(router.currentRoute.value.path).toBe('/')
      // In place: the page mounts again in Office, nothing reloads.
      expect(pageMounts).toBe(mounts + 1)
      expect(block()?.textContent).toContain('Office')
      expect(assign).not.toHaveBeenCalled()
    })

    it('switches from the Dashboard too, where going home is no move at all', async () => {
      const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
      await openAt('/', [home, office])
      const mounts = pageMounts
      block()?.click()
      await flushPromises()
      items()
        .filter((item) => item.getAttribute('role') === 'menuitemradio')[1]
        ?.click()
      await flushPromises()
      expect(useAuthStore().activeWorkspaceId).toBe(office.id)
      // The Dashboard was on screen: it mounts again in Office.
      expect(pageMounts).toBe(mounts + 1)
      expect(assign).not.toHaveBeenCalled()
    })

    it('keeps the workspace when the open page is not left', async () => {
      const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
      const router = await openAt('/classes/new', [home, office])
      block()?.click()
      await flushPromises()
      items()
        .filter((item) => item.getAttribute('role') === 'menuitemradio')[1]
        ?.click()
      await flushPromises()
      expect(router.currentRoute.value.path).toBe('/classes/new')
      expect(useAuthStore().activeWorkspaceId).toBe(home.id)
      expect(assign).not.toHaveBeenCalled()
    })

    const entry = (label: string) =>
      items().find((item) => item.textContent?.trim() === label) ?? null
    const dialog = () => document.body.querySelector<HTMLElement>('dialog[open]')

    it('lists Manage workspaces under the workspaces, no New workspace, and Sign out under a line of its own', async () => {
      await openAt('/', [home, office])
      block()?.click()
      await flushPromises()
      // The menu's rows in order as they are read (a badge's initial is not), a line as '—'.
      const words = (row: Element) =>
        [...row.childNodes]
          .filter(
            (node) => !(node instanceof Element && node.getAttribute('aria-hidden') === 'true'),
          )
          .map((node) => node.textContent)
          .join('')
          .trim()
      const list = block()?.getAttribute('aria-controls')
      const rows = [...(document.getElementById(list ?? '')?.children ?? [])]
        .filter((row) => row.getAttribute('role') !== 'presentation')
        .map((row) => (row.getAttribute('role') === 'separator' ? '—' : words(row)))
      expect(rows).toEqual([
        'Home',
        'Office',
        'Manage workspaces',
        '—',
        'Settings',
        '—',
        'Sign out',
      ])
      expect(rows.some((label) => label?.includes('…'))).toBe(false)
    })

    it('draws a glyph before Manage workspaces, as before Settings and Sign out', async () => {
      await openAt('/', [home, office])
      block()?.click()
      await flushPromises()
      for (const label of ['Manage workspaces', 'Settings', 'Sign out']) {
        const row = entry(label)?.closest('[role="menuitem"]')
        expect(row?.querySelector('[aria-hidden="true"] svg'), label).toBeInstanceOf(SVGElement)
      }
    })

    it('opens Settings on the workspace in use over the open page from Manage workspaces', async () => {
      const router = await openAt('/things', [home, office])
      block()?.click()
      await flushPromises()
      entry('Manage workspaces')?.closest('a')?.click()
      await flushPromises()
      expect(router.currentRoute.value.path).toBe('/settings/general')
      // The page stays under the dialog.
      expect(document.body.textContent).toContain('page')
      expect(dialog()?.querySelector('[aria-current="page"]')?.textContent).toContain('General')
    })

    it('shows a workspace’s picture on the block, in the menu and in the Settings switcher', async () => {
      const picture = `/api/workspaces/${home.id}/avatar/abcdef0123456789`
      const blobs = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:home-picture')
      vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
      const quiet = network.answer
      network.answer = async (input) => {
        const url = new URL(input instanceof Request ? input.url : String(input), 'https://x.test')
        return url.pathname === picture
          ? new Response(new Blob(['webp'], { type: 'image/webp' }))
          : new Response(null, { status: 404 })
      }
      try {
        await openAt('/settings/general', [{ ...home, avatar: picture }, office])
        await vi.waitFor(() => expect(blobs).toHaveBeenCalled())
        await flushPromises()
        const shown = (scope: Element | null | undefined) =>
          scope?.querySelector('.ik-avatar img')?.getAttribute('src') ?? null
        expect(shown(block()?.querySelector('.ik-app-account__badge'))).toBe('blob:home-picture')
        const switcher = dialog()?.querySelector(
          '.ik-settings-dialog__switcher .ik-action-menu__trigger',
        )
        expect(shown(switcher)).toBe('blob:home-picture')
        block()?.click()
        await flushPromises()
        const radios = items().filter((item) => item.getAttribute('role') === 'menuitemradio')
        const byName = (name: string) => radios.find((item) => item.textContent?.includes(name))
        expect(shown(byName('Home'))).toBe('blob:home-picture')
        // Office has none: its initial stands.
        expect(shown(byName('Office'))).toBeNull()
      } finally {
        network.answer = quiet
      }
    })

    it('opens the New workspace dialog from the Settings switcher', async () => {
      await openAt('/settings/general', [home, office])
      dialog()
        ?.querySelector<HTMLElement>('.ik-settings-dialog__switcher .ik-action-menu__trigger')
        ?.click()
      await flushPromises()
      const create = [...document.body.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
        (item) => item.textContent?.trim() === 'New workspace',
      )
      expect(create, 'the switcher offers New workspace').toBeInstanceOf(HTMLElement)
      create?.click()
      await flushPromises()
      const opened = [...document.body.querySelectorAll<HTMLElement>('dialog[open]')].find(
        (one) => one.querySelector('h2')?.textContent === 'New workspace',
      )
      expect(opened, 'the New workspace dialog is open').toBeInstanceOf(HTMLDialogElement)
      expect(opened?.querySelector('input[aria-label="Name"]')).toBeInstanceOf(HTMLInputElement)
    })

    it('switches from the Settings switcher in place and opens Settings again on the same page', async () => {
      const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
      const router = await openAt('/settings/general', [home, office])
      dialog()
        ?.querySelector<HTMLElement>('.ik-settings-dialog__switcher .ik-action-menu__trigger')
        ?.click()
      await flushPromises()
      // The switcher's own menu, not the account menu's (also in the page).
      const other = [
        ...(dialog()?.querySelectorAll<HTMLElement>('[role="menuitemradio"]') ?? []),
      ].find((item) => item.textContent?.includes('Office'))
      expect(other, "Settings' switcher lists Office").toBeInstanceOf(HTMLElement)
      other?.click()
      await flushPromises()
      expect(useAuthStore().activeWorkspaceId).toBe(office.id)
      expect(router.currentRoute.value.path).toBe('/settings/general')
      expect(dialog(), 'Settings is open again').toBeInstanceOf(HTMLElement)
      expect(assign).not.toHaveBeenCalled()
    })
  })

  it('opens the old Settings address as the dialog over the Dashboard', async () => {
    const router = await openAt('/settings')
    expect(router.currentRoute.value.path).toBe('/settings')
    expect(document.body.querySelector('dialog[open]')?.textContent).toContain('Account')
    expect(document.body.textContent).toContain('page')
  })
})
