// Settings is a dialog over the page the user is on: opened from the account
// menu's "Manage workspaces" it stands over the open page (which stays) on the
// workspace in use's General, every page a flat URL in the kit's groups, Tab
// stays inside, and Escape goes back to the page. General carries
// Thinginator's Default currency row; Members greys a row the server says may
// not be removed, with its reason. On a phone it is a sheet over the whole
// screen with the sections as a list, a section's screen with one way back.
// In Chromium, with the kit's stylesheet; the API is answered here.
import '@inator/ui-kit/style/core.css'
import { installModalRoutes, modalRoute } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import App from '../../src/App.vue'
import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'

const home = {
  id: '019f71aa-0000-7000-8000-0000000000a1',
  name: 'Home',
  kind: 'personal',
  role: 'owner',
}
const office = {
  id: '019f71aa-0000-7000-8000-0000000000a2',
  name: 'Office',
  kind: 'shared',
  role: 'owner',
}

const homeDetail = {
  ...home,
  default_currency: 'UAH',
  warranty_soon_days: 30,
  warranty_ended_days: 7,
  default_search: 'status:owned -is:place',
  created_at: '2026-10-01T10:00:00Z',
  default_classes: [],
  contents: { things: 37, places: 4, classes: 3, photos: 12, documents: 1, file_bytes: 0 },
  members: [
    {
      user_id: '019f71aa-0000-7000-8000-000000000001',
      username: 'misaka',
      role: 'owner',
      joined_at: '2026-10-01T10:00:00Z',
      last_seen: '2026-11-14T10:00:00Z',
      you: true,
      personal_owner: true,
      can_remove: false,
      can_change_role: false,
      reasons: {
        remove: 'That’s you: leave from General',
        change_role: 'Your personal workspace stays yours',
      },
    },
    {
      user_id: '019f71aa-0000-7000-8000-000000000002',
      username: 'asuka',
      role: 'editor',
      joined_at: '2026-10-02T10:00:00Z',
      last_seen: null,
      you: false,
      personal_owner: false,
      can_remove: true,
      can_change_role: true,
      reasons: { remove: null, change_role: null },
    },
  ],
  invites: [],
  leave_blocked: 'personal',
  delete_blocked: 'personal',
}

// Settings → Notifications' answers: the digest's time and zone, the events.
const digest = {
  enabled: false,
  send_at: '09:00:00',
  time_zone: 'Europe/Kyiv',
  push_available: false,
}
const notificationPrefs = {
  events: [
    {
      key: 'maintenance.due',
      label: 'Maintenance due',
      description: '',
      channels: { inbox: true },
    },
  ],
  channels: [{ key: 'inbox', label: 'In app', available: true }],
  quiet_hours: { from: null, to: null, time_zone: 'Europe/Kyiv' },
  ntfy: null,
}

let wrapper: ReturnType<typeof mount> | null = null
// What GET /api/tokens answers (backend-kit's ApiTokenOut list).
let tokenList: unknown[] = []
// More of /auth/me for one test (the account's picture and where it came from).
let userExtra: Record<string, unknown> = {}

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  tokenList = []
  userExtra = {}
  sessionStorage.clear()
  document.body.innerHTML = ''
})

async function openAt(path: string) {
  mocks.fetcher.mockImplementation(async (input: unknown) => {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href)
    if (url.pathname === `/api/workspaces/${home.id}`) return Response.json(homeDetail)
    if (url.pathname === '/api/tokens') return Response.json(tokenList)
    if (url.pathname === '/api/invites') return Response.json([])
    if (url.pathname === '/api/account/maintenance-digest') return Response.json(digest)
    if (url.pathname === '/api/notifications/preferences') return Response.json(notificationPrefs)
    return new Response(null, { status: 404 })
  })
  setActivePinia(createPinia())
  useAuthStore().applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'misaka',
    email: 'misaka@example.test',
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [home, office],
    default_workspace_id: home.id,
    ...userExtra,
  } as unknown as User)
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  const pageView = { render: () => h('p', { id: 'the-page' }, 'the things page') }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: pageView },
      { path: '/things', component: pageView },
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push(path)
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return router
}

const settings = () => document.querySelector<HTMLDialogElement>('dialog.ik-settings-dialog[open]')
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
}

function byText(selector: string, text: string, scope: ParentNode = document): HTMLElement {
  const found = [...scope.querySelectorAll<HTMLElement>(selector)].find(
    (one) => one.textContent?.trim() === text,
  )
  if (!found) throw new Error(`no ${selector} "${text}"`)
  return found
}

const navLabels = (dialog: HTMLElement) =>
  [...dialog.querySelectorAll('.ik-settings-dialog__nav .ik-settings-dialog__label')].map((one) =>
    one.textContent?.trim(),
  )

describe('Settings on a desktop', () => {
  it('opens over the page on the workspace’s General from Manage workspaces, Escape back to the page', async () => {
    await page.viewport(1280, 800)
    const router = await openAt('/things')
    document.querySelector<HTMLElement>('[aria-haspopup="menu"][aria-expanded]')?.click()
    await settle()
    byText('[role="menuitem"]', 'Manage workspaces').click()
    await settle()

    expect(router.currentRoute.value.path).toBe('/settings/general')
    const dialog = settings()
    if (!dialog) throw new Error('Settings did not open')
    // The page stays under the dialog, and the dialog is a card inside the window.
    expect(document.getElementById('the-page')?.textContent).toBe('the things page')
    const box = dialog.querySelector('.ik-settings-dialog__panel')!.getBoundingClientRect()
    expect(box.width).toBeLessThan(1280)
    expect(box.left).toBeGreaterThan(0)
    // Account, Security and Workspace, the switcher naming the workspace in use; no Instance for a member.
    expect(
      [...dialog.querySelectorAll('.ik-settings-dialog__group-label')].map((one) =>
        one.textContent?.trim(),
      ),
    ).toEqual(['Account', 'Security', 'Workspace'])
    expect(navLabels(dialog)).toEqual([
      'Account',
      'Preferences',
      'Notifications',
      'API tokens',
      'Invites',
      'Sessions',
      'General',
      'Members',
      'Member invites',
    ])
    expect(dialog.querySelector('.ik-settings-dialog__switcher')?.textContent).toContain('Home')

    // General: the kit's page with Thinginator's rows after the name.
    const currency = byText(
      '.ik-settings-row__label',
      'Default currency',
      dialog,
    ).closest<HTMLElement>('.ik-settings-row')
    const combo = currency?.querySelector<HTMLElement>('[aria-label="Default currency"]')
    expect(combo, 'a Default currency picker').not.toBeNull()
    expect(currency?.textContent).toContain('UAH')
    expect(dialog.textContent).toContain('37 things · 4 places · 3 classes')

    // Tab never reaches the page under the dialog: it goes round the dialog's
    // controls (past the last one the browser's own chrome, here the body).
    // Each control Tab reaches is recorded in the page as focus lands on it,
    // so the 40 presses go as one command, not 40 round trips to the browser
    // (a few hundred ms each on a loaded runner).
    const visited = new Set<Element>()
    const outside: string[] = []
    const record = (event: FocusEvent) => {
      const target = event.target
      if (!(target instanceof Element) || target === document.body) return
      if (dialog.contains(target)) visited.add(target)
      else outside.push(target.outerHTML.slice(0, 80))
    }
    document.addEventListener('focusin', record)
    try {
      await userEvent.keyboard('{Tab}'.repeat(40))
    } finally {
      document.removeEventListener('focusin', record)
    }
    expect(outside).toEqual([])
    expect(visited.size).toBeGreaterThan(5)

    // From the dialog's own control (where the Tab round stops depends on how many
    // controls it has; Escape in a filled search field clears it first).
    dialog.querySelector<HTMLElement>('.ik-settings-dialog__close')?.focus()
    await userEvent.keyboard('{Escape}')
    await settle()
    expect(router.currentRoute.value.path).toBe('/things')
    expect(settings()).toBeNull()
    expect(document.getElementById('the-page')).not.toBeNull()
  })

  it('a link to a setting opens General on it, marked and focused; the search finds a setting by name', async () => {
    await page.viewport(1280, 800)
    const router = await openAt('/settings/general#default-search')
    const field = () => document.querySelector<HTMLElement>('[aria-label="Default search"]')
    for (let i = 0; i < 40 && document.activeElement !== field(); i += 1) await settle()
    expect(document.activeElement).toBe(field())
    const row = field()!.closest<HTMLElement>('[data-settings-anchor]')
    expect(row?.dataset.settingsAnchor).toBe('default-search')
    expect(row?.classList.contains('ik-settings-anchor--flash')).toBe(true)
    const box = row!.getBoundingClientRect()
    expect(box.top).toBeGreaterThanOrEqual(0)
    expect(box.bottom).toBeLessThanOrEqual(window.innerHeight)

    await router.push('/settings/account')
    await settle()
    const search = settings()!.querySelector<HTMLInputElement>('.ik-settings-dialog__search input')!
    search.focus()
    await userEvent.keyboard('warranty')
    await settle()
    expect(
      [...settings()!.querySelectorAll<HTMLAnchorElement>('.ik-settings-dialog__row--anchor')].map(
        (one) => [one.textContent?.trim(), one.getAttribute('href')],
      ),
    ).toEqual([
      ['Warranty ends soon', '/settings/general#warranty-soon'],
      ['Keep ended warranties on the dashboard', '/settings/general#warranty-ended'],
    ])
  })

  it('greys a member the server says may not be removed, with its reason', async () => {
    await page.viewport(1280, 800)
    await openAt('/settings/members')
    await settle()
    const dialog = settings()
    if (!dialog) throw new Error('Settings did not open')
    const actionsFor = (name: string) =>
      dialog.querySelector<HTMLElement>(`[aria-label="Actions for ${name}"]`)

    // The row's own menu (each row's trigger controls its own).
    async function removeFor(name: string) {
      const trigger = actionsFor(name)
      trigger?.click()
      await settle()
      const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
      return menu?.querySelector<HTMLButtonElement>('[role="menuitem"][data-row="remove"]')
    }

    const own = await removeFor('misaka')
    expect(own?.disabled).toBe(true)
    expect(own?.textContent).toContain('That’s you: leave from General')
    actionsFor('misaka')?.click()
    await settle()
    expect(settings(), 'closing the menu leaves Settings open').not.toBeNull()

    const other = await removeFor('asuka')
    expect(other?.disabled).toBe(false)
  })

  it('says when an API token expires and was last used: the moment, and how far it is', async () => {
    await page.viewport(1280, 800)
    const now = Date.now()
    const DAY = 86_400_000
    // 29 calendar days on, at the same wall-clock time in the browser's zone:
    // the hint counts calendar days, and 29 × 24 h across a DST change can be 28.
    const expires = new Date(now)
    expires.setDate(expires.getDate() + 29)
    tokenList = [
      {
        id: '019f71aa-0000-7000-8000-0000000000t1',
        name: 'backup server',
        prefix: 'tk_',
        last4: 'a1b2',
        created: new Date(now - 30 * DAY).toISOString(),
        last_used: new Date(now - 2 * 3_600_000).toISOString(),
        expires: expires.toISOString(),
        status: 'active',
        workspace_id: home.id,
      },
    ]
    await openAt('/settings/tokens')
    await settle()
    const dialog = settings()
    if (!dialog) throw new Error('Settings did not open')
    dialog.querySelector<HTMLElement>('.ik-settings-list-table__row')?.click()
    await settle()
    const meta = [...dialog.querySelectorAll('.ik-settings-list-detail__meta span')].map((one) =>
      one.textContent?.trim(),
    )
    // The date and time, then the hint, and no zone after the time: every
    // date is in the reader's one zone ("expires 2026-12-24 16:30 (in 29 days)").
    expect(meta.find((text) => text?.startsWith('expires'))).toMatch(
      /^expires .*\d:\d\d(\s?[AP]M)? \(in 29 days\)$/,
    )
    expect(meta.find((text) => text?.startsWith('last used'))).toMatch(
      /^last used .*\d:\d\d(\s?[AP]M)? \(2 hours ago\)$/,
    )
    // The table says how far off the expiry is, and only that.
    const heads = [...dialog.querySelectorAll('.ik-settings-list-table th')].map((th) =>
      th.textContent?.replace(/[↑↓]/g, '').trim(),
    )
    expect(heads).toEqual(['Name', 'ID', 'Last used', 'Expires', 'Workspace', 'Actions'])
    expect(dialog.querySelector('.ik-settings-list-table__expires')?.textContent?.trim()).toBe(
      'in 29 days',
    )
    // No list scrolls sideways at the dialog's width.
    const scroller = dialog.querySelector<HTMLElement>('.ik-settings-list__scroll')
    expect(scroller && scroller.scrollWidth <= scroller.clientWidth + 1).toBe(true)

    // On a phone: a chip by the name.
    await page.viewport(390, 844)
    await settle()
    const chip = settings()?.querySelector('.ik-settings-list-table__name .ik-chip')
    expect(chip?.textContent?.trim()).toBe('in 29 days')
  })
})

describe('Settings → Account → Profile', () => {
  it('marks a picture synced from single sign-on and offers no Remove for it; the avatar opens the photo menu', async () => {
    await page.viewport(1280, 800)
    userExtra = {
      avatar: '/api/avatars/019f71aa-0000-7000-8000-000000000001/abcdef0123456789',
      avatar_source: 'sso',
      avatar_sso_label: 'Authentik',
    }
    await openAt('/settings/account')
    await settle()
    const dialog = settings()!
    const description = dialog.querySelector('.ik-settings-row__description')!
    expect([...description.children].map((line) => line.textContent?.trim())).toEqual([
      'misaka@example.test',
      'Photo synced from Authentik',
    ])
    const row = description.closest('.ik-settings-row')!
    const words = [...row.querySelectorAll('button')].map((one) => one.textContent?.trim())
    expect(words).not.toContain('Change')
    expect(words).not.toContain('Remove')

    await page.getByRole('button', { name: 'Change photo' }).click()
    const menu = page.getByRole('menu', { name: 'Change photo' })
    await expect.element(menu.getByRole('menuitem', { name: 'Upload photo' })).toBeEnabled()
    const remove = menu.getByRole('menuitem', { name: /^Remove photo/ })
    await expect.element(remove).toBeDisabled()
    expect(remove.element().textContent).toContain(
      'Synced from Authentik. Change it there, or upload your own.',
    )
  })

  it('offers Remove photo for an uploaded picture, with no marker', async () => {
    await page.viewport(1280, 800)
    userExtra = {
      avatar: '/api/avatars/019f71aa-0000-7000-8000-000000000001/abcdef0123456789',
      avatar_source: 'upload',
      avatar_sso_label: null,
    }
    await openAt('/settings/account')
    await settle()
    expect(settings()!.querySelector('.ik-settings-row__description')!.textContent).not.toMatch(
      /synced/i,
    )
    await page.getByRole('button', { name: 'Change photo' }).click()
    await expect
      .element(
        page
          .getByRole('menu', { name: 'Change photo' })
          .getByRole('menuitem', { name: 'Remove photo' }),
      )
      .toBeEnabled()
  })
})

describe('Settings → Notifications → Maintenance', () => {
  // The zone line's link reads as the line: its colour, a faint underline (a
  // link still, on a phone too) and the full one when it is pointed at or
  // focused. It opens Preferences on its Time zone.
  it('links to Preferences’ Time zone in the line’s own colour, faintly underlined, fully on hover', async () => {
    await page.viewport(1280, 800)
    const router = await openAt('/settings/notifications')
    let link: HTMLAnchorElement | undefined
    for (let i = 0; i < 40 && !link; i += 1) {
      await settle()
      link = [...document.querySelectorAll<HTMLAnchorElement>('dialog[open] a')].find(
        (one) => one.textContent?.trim() === 'change in Preferences',
      )
    }
    if (!link) throw new Error('no link to Preferences')
    const line = link.closest<HTMLElement>('.ik-settings-row__description')!
    const look = () => {
      const style = getComputedStyle(link!)
      return {
        color: style.color,
        underline: style.textDecorationLine,
        full: style.textDecorationColor === style.color,
      }
    }
    expect(look()).toEqual({
      color: getComputedStyle(line).color,
      underline: 'underline',
      full: false,
    })
    await userEvent.hover(link)
    expect(look().full).toBe(true)
    await userEvent.unhover(link)
    expect(look().full).toBe(false)

    await userEvent.click(link)
    const zone = () => document.activeElement?.closest<HTMLElement>('[data-settings-anchor]')
    for (let i = 0; i < 40 && zone()?.dataset.settingsAnchor !== 'time-zone'; i += 1) await settle()
    expect(router.currentRoute.value.path).toBe('/settings/preferences')
    expect(zone()?.dataset.settingsAnchor).toBe('time-zone')
  })
})

describe('Settings on a phone', () => {
  it('is a sheet over the whole screen: the sections, a section, and back to them', async () => {
    await page.viewport(390, 844)
    const router = await openAt('/settings')
    const dialog = settings()
    if (!dialog) throw new Error('Settings did not open')
    const box = dialog.getBoundingClientRect()
    expect(box.width).toBeGreaterThanOrEqual(389)
    expect(box.left).toBeLessThanOrEqual(1)
    const index = dialog.querySelector('.ik-settings-dialog__index')
    expect(index?.textContent).toContain('General')

    byText('.ik-settings-dialog__index a', 'General', dialog).click()
    await settle()
    expect(router.currentRoute.value.path).toBe('/settings/general')
    expect(dialog.textContent).toContain('Default currency')

    dialog.querySelector<HTMLElement>('.ik-settings-dialog__back')?.click()
    await settle()
    expect(router.currentRoute.value.path).toBe('/settings')
    expect(dialog.querySelector('.ik-settings-dialog__index')).not.toBeNull()
  })
})
