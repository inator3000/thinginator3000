// The workspace settings store across an in-place workspace switch: a read
// started in one workspace and answered after the switch must not become the
// next workspace's default search, currency and warranty days. The real API
// client runs; only the network under it is replaced, answering per workspace.
// A currency saved in Settings before anything read the store leaves the
// rest of the workspace's settings still to be read, and a workspace whose
// read fails starts from what every workspace starts with, not from the one
// left.
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'
import { useSettingsStore } from '../../src/stores/settings'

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

const settingsOf = {
  [home.id]: {
    default_currency: 'USD',
    default_search: 'tag:lab',
    warranty_soon_days: 10,
    warranty_ended_days: 3,
  },
  [office.id]: {
    default_currency: 'PLN',
    default_search: 'status:owned',
    warranty_soon_days: 60,
    warranty_ended_days: 14,
  },
}

beforeEach(() => {
  mocks.fetcher.mockReset()
  setActivePinia(createPinia())
  useAuthStore().applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'misaka',
    email: null,
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [home, office],
    default_workspace_id: home.id,
  } as unknown as User)
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
})

afterEach(() => {
  sessionStorage.clear()
})

function answerPerWorkspace(failing: string[] = []): string[] {
  const asked: string[] = []
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    const id = request.headers.get('X-Workspace-ID') ?? ''
    asked.push(id)
    if (failing.includes(id)) return Response.json({ detail: 'unavailable' }, { status: 503 })
    return Response.json(settingsOf[id])
  })
  return asked
}

describe('the settings store', () => {
  it('still reads the default search and warranty windows after Settings saved a currency', async () => {
    const asked = answerPerWorkspace()
    const auth = useAuthStore()
    const settings = useSettingsStore()
    auth.setActiveWorkspace(home.id)
    // A fresh tab opens Settings → General first and picks a currency there.
    settings.adoptDefaultCurrency('UAH')
    expect(settings.defaultCurrency).toBe('UAH')
    // Then the Things page asks for the settings it searches by.
    await settings.load()
    await flushPromises()

    expect(asked).toEqual([home.id])
    expect(settings.defaultSearch).toBe('tag:lab')
    expect(settings.warrantySoonDays).toBe(10)
    expect(settings.warrantyEndedDays).toBe(3)
  })

  it("does not keep the workspace left's settings when the new one's read fails", async () => {
    answerPerWorkspace([office.id])
    const auth = useAuthStore()
    const settings = useSettingsStore()
    auth.setActiveWorkspace(home.id)
    await settings.load()
    expect(settings.defaultSearch).toBe('tag:lab')

    auth.setActiveWorkspace(office.id)
    await settings.load()
    await flushPromises()

    expect(settings.defaultSearch).toBe('status:owned -is:place')
    expect(settings.defaultCurrency).toBe('EUR')
    expect(settings.warrantySoonDays).toBe(30)
    expect(settings.warrantyEndedDays).toBe(7)
  })

  // Settings → General in Office, before any page read Office's settings.
  const saves = {
    currency: (settings: ReturnType<typeof useSettingsStore>) => {
      settings.adoptDefaultCurrency('UAH')
      return () => expect(settings.defaultCurrency).toBe('UAH')
    },
    'warranty windows': (settings: ReturnType<typeof useSettingsStore>) => {
      settings.adoptWarrantyWindows(45, 5)
      return () => expect([settings.warrantySoonDays, settings.warrantyEndedDays]).toEqual([45, 5])
    },
    'default search': (settings: ReturnType<typeof useSettingsStore>) => {
      settings.adoptDefaultSearch(office.id, 'tag:office')
      return () => expect(settings.defaultSearch).toBe('tag:office')
    },
  }
  for (const [what, save] of Object.entries(saves))
    it(`keeps the ${what} Settings saved for the new workspace when its read fails`, async () => {
      answerPerWorkspace([office.id])
      const auth = useAuthStore()
      const settings = useSettingsStore()
      auth.setActiveWorkspace(home.id)
      await settings.load()
      auth.setActiveWorkspace(office.id)
      const kept = save(settings)
      await settings.load()
      await flushPromises()

      kept()
      // Nothing of Home's: what was not saved is what every workspace starts with.
      expect(settings.defaultCurrency).not.toBe('USD')
      expect(settings.defaultSearch).not.toBe('tag:lab')
      expect(settings.warrantySoonDays).not.toBe(10)
    })

  it('reads the first workspace again on the way back after the other one failed', async () => {
    const asked = answerPerWorkspace([office.id])
    const auth = useAuthStore()
    const settings = useSettingsStore()
    auth.setActiveWorkspace(home.id)
    await settings.load()
    auth.setActiveWorkspace(office.id)
    await settings.load()
    auth.setActiveWorkspace(home.id)
    await settings.load()
    await flushPromises()

    expect(asked).toEqual([home.id, office.id, home.id])
    expect(settings.defaultSearch).toBe('tag:lab')
    expect(settings.defaultCurrency).toBe('USD')
    expect(settings.warrantySoonDays).toBe(10)
  })

  it("does not bring the other workspace's saved currency back to the first one", async () => {
    answerPerWorkspace()
    const auth = useAuthStore()
    const settings = useSettingsStore()
    auth.setActiveWorkspace(home.id)
    await settings.load()
    auth.setActiveWorkspace(office.id)
    settings.adoptDefaultCurrency('UAH')
    auth.setActiveWorkspace(home.id)
    await settings.load()
    await flushPromises()

    expect(settings.defaultCurrency).toBe('USD')
    expect(settings.defaultSearch).toBe('tag:lab')
  })

  it('keeps a currency Settings saved when the read after it fails', async () => {
    answerPerWorkspace([home.id])
    const auth = useAuthStore()
    const settings = useSettingsStore()
    auth.setActiveWorkspace(home.id)
    settings.adoptDefaultCurrency('UAH')
    await settings.load()
    await flushPromises()

    expect(settings.defaultCurrency).toBe('UAH')
  })

  it("does not take the workspace left's late answer as the new one's settings", async () => {
    const held: Array<() => void> = []
    const asked: string[] = []
    mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
      const request = input instanceof Request ? input : new Request(String(input), init)
      const id = request.headers.get('X-Workspace-ID') ?? ''
      asked.push(id)
      const answer = () => Response.json(settingsOf[id])
      // Home's read is slow: it answers only once released.
      if (id === home.id)
        return new Promise<Response>((resolve) => held.push(() => resolve(answer())))
      return answer()
    })
    const auth = useAuthStore()
    const settings = useSettingsStore()
    auth.setActiveWorkspace(home.id)
    const inHome = settings.load()
    auth.setActiveWorkspace(office.id)
    await settings.load()
    held.forEach((release) => release())
    await inHome
    await flushPromises()

    expect(asked).toEqual([home.id, office.id])
    expect(settings.defaultSearch).toBe('status:owned')
    expect(settings.defaultCurrency).toBe('PLN')
    expect(settings.warrantySoonDays).toBe(60)

    // Back in Home, whose late answer was dropped: it is read again.
    auth.setActiveWorkspace(home.id)
    const again = settings.load()
    await flushPromises()
    held.forEach((release) => release())
    await again
    expect(asked).toEqual([home.id, office.id, home.id])
    expect(settings.defaultSearch).toBe('tag:lab')
    expect(settings.defaultCurrency).toBe('USD')
  })

  it("keeps the workspace it was asked for through a 401's refresh and retry", async () => {
    // Home's read is refused (the access token expired); while the refresh
    // is out the user goes to Office and, before the retry is answered,
    // back to Home. The retry must still ask for Home's settings.
    let releaseRefresh = () => {}
    let releaseRetry = () => {}
    const asked: string[] = []
    let refused = false
    mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
      const request = input instanceof Request ? input : new Request(String(input), init)
      if (new URL(request.url).pathname.endsWith('/auth/refresh')) {
        return new Promise<Response>((resolve) => {
          releaseRefresh = () => resolve(Response.json({ access_token: 'refreshed-access-token' }))
        })
      }
      const id = request.headers.get('X-Workspace-ID') ?? ''
      asked.push(id)
      if (!refused) {
        refused = true
        return Response.json({ detail: 'Token expired' }, { status: 401 })
      }
      return new Promise<Response>((resolve) => {
        releaseRetry = () => resolve(Response.json(settingsOf[id]))
      })
    })
    const auth = useAuthStore()
    const settings = useSettingsStore()
    auth.setActiveWorkspace(home.id)
    const inHome = settings.load()
    await flushPromises()
    auth.setActiveWorkspace(office.id)
    releaseRefresh()
    await flushPromises()
    auth.setActiveWorkspace(home.id)
    releaseRetry()
    await inHome
    await flushPromises()

    expect(asked).toEqual([home.id, home.id])
    expect(settings.defaultSearch).toBe('tag:lab')
    expect(settings.defaultCurrency).toBe('USD')
  })
})
