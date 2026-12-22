// A link that names a workspace (a maintenance digest's notification: one per
// workspace) opens in that workspace, whichever one the tab was in, and the
// address keeps only the page. A workspace the account is not in changes
// nothing. The open page's leave question comes first and is asked once: kept
// edits keep the page and the workspace. The app's own router runs; only the
// network under it is replaced.
import { clearToasts, Toaster } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, type Pinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { onBeforeRouteLeave, RouterView } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { setTokensFromResponse } from '../../src/api/client'
import { router } from '../../src/router'
import { useAuthStore } from '../../src/stores/auth'

const home = {
  id: '019f71aa-0000-7000-8000-0000000000a1',
  name: 'Home',
  kind: 'personal',
  role: 'owner',
}
const garage = {
  id: '019f71aa-0000-7000-8000-0000000000a2',
  name: 'Garage',
  kind: 'shared',
  role: 'editor',
}

let pinia: Pinia
let wrapper: ReturnType<typeof mount> | undefined

beforeEach(async () => {
  sessionStorage.clear()
  localStorage.clear()
  pinia = createPinia()
  setActivePinia(pinia)
  mocks.fetcher.mockReset()
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    if (new URL(request.url).pathname.endsWith('/auth/me')) {
      return Response.json({
        id: '019f71aa-0000-7000-8000-000000000001',
        username: 'jordan',
        email: null,
        avatar_url: null,
        locale: 'en',
        is_admin: false,
        workspaces: [home, garage],
        default_workspace_id: home.id,
      })
    }
    return Response.json({ detail: 'Not found' }, { status: 404 })
  })
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  await router.push('/things')
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

it("opens a digest's link in the workspace it names", async () => {
  const auth = useAuthStore()
  expect(String(auth.activeWorkspaceId)).toBe(home.id)

  await router.push(`/maintenance?due=overdue&workspace=${garage.id}`)
  await flushPromises()

  expect(String(auth.activeWorkspaceId)).toBe(garage.id)
  expect(router.currentRoute.value.fullPath).toBe('/maintenance?due=overdue')
})

it('stays in the workspace it is in for a workspace the account is not in', async () => {
  const auth = useAuthStore()

  await router.push('/maintenance?due=7&workspace=019f71aa-0000-7000-8000-0000000000ff')
  await flushPromises()

  expect(String(auth.activeWorkspaceId)).toBe(home.id)
  expect(router.currentRoute.value.fullPath).toBe('/maintenance?due=7')
})

it('says that a link is for a workspace the account is not in, and where the page is', async () => {
  wrapper = mount(
    { render: () => [h(RouterView), h(Toaster)] },
    { global: { plugins: [router, pinia] }, attachTo: document.body },
  )
  await router.push('/maintenance?due=7&workspace=019f71aa-0000-7000-8000-0000000000ff')
  await flushPromises()

  expect(document.body.textContent).toContain('a workspace you are not in')
  expect(document.body.textContent).toContain('“Home”')
  clearToasts()
  await router.push(`/maintenance?due=7&workspace=${garage.id}`)
  await flushPromises()
  expect(document.body.textContent).not.toContain('a workspace you are not in')
})

it("switches a tab already on the link's page", async () => {
  const auth = useAuthStore()
  await router.push('/maintenance?due=overdue')

  await router.push(`/maintenance?due=overdue&workspace=${garage.id}`)
  await flushPromises()

  expect(String(auth.activeWorkspaceId)).toBe(garage.id)
  expect(router.currentRoute.value.fullPath).toBe('/maintenance?due=overdue')
})

// A page with unsaved edits whose leave question gets `answers` in turn
// (true: discard, false: keep editing); a fresh route for each test.
async function editingPage(...answers: boolean[]) {
  const asked = { count: 0 }
  if (router.hasRoute('editing')) router.removeRoute('editing')
  router.addRoute({
    name: 'editing',
    path: '/editing',
    component: {
      setup() {
        onBeforeRouteLeave(() => answers[asked.count++] ?? false)
        return () => h('p', 'editing')
      },
    },
  })
  wrapper = mount({ render: () => h(RouterView) }, { global: { plugins: [router, pinia] } })
  await router.push('/editing')
  await flushPromises()
  return asked
}

it('keeps the page and its workspace when the open page keeps its edits', async () => {
  const auth = useAuthStore()
  const asked = await editingPage(false)

  await router.push(`/maintenance?due=overdue&workspace=${garage.id}`).catch(() => undefined)
  await flushPromises()

  expect(asked.count).toBe(1)
  expect(router.currentRoute.value.fullPath).toBe('/editing')
  expect(String(auth.activeWorkspaceId)).toBe(home.id)
})

it('asks the open page once, then opens the link in its workspace', async () => {
  const auth = useAuthStore()
  // Discard; were it asked again, Keep editing.
  const asked = await editingPage(true, false)

  await router.push(`/maintenance?due=overdue&workspace=${garage.id}`).catch(() => undefined)
  await flushPromises()

  expect(asked.count).toBe(1)
  expect(String(auth.activeWorkspaceId)).toBe(garage.id)
  expect(router.currentRoute.value.fullPath).toBe('/maintenance?due=overdue')
})

// A label's QR link, followed: the Thing it opens and the workspaces its number was looked up in.
async function followLabel(link: string) {
  const garageBox = '019f71aa-0000-7000-8000-0000000000b4'
  const lookups: (string | null)[] = []
  const answer = mocks.fetcher.getMockImplementation()!
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    const path = new URL(request.url).pathname
    if (path.endsWith('/things/by-asset/42')) {
      const workspace = request.headers.get('X-Workspace-ID')
      lookups.push(workspace)
      // Home has a 000-042 too: the label is Garage's.
      return Response.json({ id: workspace === garage.id ? garageBox : 'home-thing' })
    }
    if (path.includes('/api/things/'))
      return Response.json({ detail: 'Not found' }, { status: 404 })
    return answer(input, init)
  })
  wrapper?.unmount()
  wrapper = mount({ render: () => h(RouterView) }, { global: { plugins: [router, pinia] } })

  await router.push(link)
  await vi.waitFor(() => expect(router.currentRoute.value.path).toMatch(/^\/things\/[^/]+$/))
  const opened = router.currentRoute.value.path.slice('/things/'.length)
  return {
    opened: opened === garageBox ? 'garage box' : opened,
    workspace: String(useAuthStore().activeWorkspaceId) === garage.id ? 'garage' : 'home',
    lookups: lookups.map((one) => (one === garage.id ? 'garage' : 'home')),
  }
}

it("opens a printed label's old link on its Thing, looking the number up in the label's workspace only", async () => {
  expect(await followLabel(`/a/000-042?workspace=${garage.id}`)).toEqual({
    opened: 'garage box',
    workspace: 'garage',
    lookups: ['garage'],
  })
})

it('opens the short link with its workspace in the path, in any case, the same way', async () => {
  for (const link of [
    `/a/${garage.id}/000-042`,
    `/A/${garage.id.toUpperCase()}/000-042`,
    `/A/${garage.id.toUpperCase()}/000-042/`,
  ]) {
    await router.push('/things')
    useAuthStore().setActiveWorkspace(home.id)
    expect(await followLabel(link), link).toEqual({
      opened: 'garage box',
      workspace: 'garage',
      lookups: ['garage'],
    })
  }
})

it('opens a link without a workspace in the workspace the tab is in', async () => {
  expect(await followLabel('/A/000-042')).toEqual({
    opened: 'home-thing',
    workspace: 'home',
    lookups: ['home'],
  })
})
