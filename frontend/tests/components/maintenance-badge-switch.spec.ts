// The nav's Maintenance badge across an in-place workspace switch made from a
// page other than the Dashboard: the switch first goes to the Dashboard (a
// read for the workspace being left), then makes the other one active. The
// badge asks the new workspace and shows its count, never the old one's, even
// when the old workspace's answer comes last. The real App.vue, the real
// switchWorkspace and the real API client run; only fetch is replaced,
// answering /maintenance/summary per X-Workspace-ID when it is let go.
import { installModalRoutes, modalRoute } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import App from '../../src/App.vue'
import { setTokensFromResponse, type User } from '../../src/api/client'
import { switchWorkspace } from '../../src/lib/workspaces'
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
// The nav counts overdue entries plus what the rules find: Home 7 + 3, Office 2 + 0.
const overdueOf: Record<string, number> = { [home.id]: 7, [office.id]: 2 }
const ruleThingsOf: Record<string, number> = { [home.id]: 3, [office.id]: 0 }

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  sessionStorage.clear()
  localStorage.clear()
})

const badge = () =>
  [...document.body.querySelectorAll<HTMLAnchorElement>('nav a[href="/maintenance"]')]
    .map((link) => link.textContent?.replace('Maintenance', '').trim())
    .join('|')

// Each answer waits to be let go, so a switch lands inside a round trip.
async function start() {
  const asked: string[] = []
  const held: Array<{ id: string; send: () => void }> = []
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    const url = new URL(request.url, 'http://localhost')
    if (!url.pathname.endsWith('/maintenance/summary')) return new Response(null, { status: 404 })
    const id = request.headers.get('X-Workspace-ID') ?? ''
    asked.push(id)
    return new Promise<Response>((resolve) =>
      held.push({
        id,
        send: () =>
          resolve(
            Response.json({
              overdue: overdueOf[id],
              rule_things: ruleThingsOf[id],
              due_soon: 0,
              today: '2026-11-19',
            }),
          ),
      }),
    )
  })
  const answer = async (id?: string) => {
    for (const one of held.filter((each) => id === undefined || each.id === id)) {
      held.splice(held.indexOf(one), 1)
      one.send()
    }
    await flushPromises()
  }

  setActivePinia(createPinia())
  const auth = useAuthStore()
  auth.applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'jordan',
    email: null,
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [home, office],
    default_workspace_id: home.id,
  } as unknown as User)
  setTokensFromResponse({ access_token: 'this-tab-access-token' })

  const page = { template: '<p>page</p>' }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: page },
      { path: '/things', component: page },
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push('/things')
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  await answer()
  expect(badge()).toBe('10')
  return { asked, answer, auth, router }
}

it("shows the new workspace's count after a switch from the Things page", async () => {
  const { asked, answer, auth, router } = await start()

  // The account menu's other workspace.
  await switchWorkspace(router, auth.setActiveWorkspace, office.id)
  await flushPromises()
  await answer()

  expect(auth.activeWorkspaceId).toBe(office.id)
  expect(asked).toContain(office.id)
  expect(badge()).toBe('2')
})

it("keeps the new workspace's count when the old workspace's answer comes last", async () => {
  const { answer, auth, router } = await start()

  await switchWorkspace(router, auth.setActiveWorkspace, office.id)
  await flushPromises()
  // Asked, not answered yet: the workspace left behind's 7 overdue and 3 found are not this one's.
  expect(badge()).toBe('')

  await answer(office.id)
  expect(badge()).toBe('2')
  await answer(home.id)
  expect(badge()).toBe('2')
})
