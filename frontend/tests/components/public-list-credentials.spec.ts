// A list's public link is used without an account: a member who opens one in
// a signed-in tab sends the list's visitor key and nothing of their session.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { api, setTokensFromResponse, workspaceStore } from '../../src/api/client'

const sent: { auth: string | null; workspace: string | null; visitor: boolean }[] = []
beforeEach(() => {
  sent.length = 0
  mocks.fetcher.mockReset()
  mocks.fetcher.mockImplementation(async (_input: unknown, init?: RequestInit) => {
    const headers = new Headers(init?.headers)
    sent.push({
      auth: headers.get('Authorization'),
      workspace: headers.get('X-Workspace-ID'),
      visitor: [...headers.keys()].some((name) => name.toLowerCase().includes('visitor')),
    })
    return Response.json({})
  })
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  setTokensFromResponse({ access_token: 'member-access-token' })
})
afterEach(() => sessionStorage.clear())

it("sends a public list's calls without the member's token or workspace", async () => {
  await api.publicList('tok')
  await api.reserve('tok', 'ref', 'ABCDEFGHJK', { count: 1, name: null })
  await api.unreserve('tok', 'ref', 'ABCDEFGHJK')
  await api.restoreReservations('tok', 'ABCDEFGHJK')
  expect(sent).toEqual([
    { auth: null, workspace: null, visitor: false },
    { auth: null, workspace: null, visitor: true },
    { auth: null, workspace: null, visitor: true },
    { auth: null, workspace: null, visitor: true },
  ])
})

it("still sends the member's token on the member's own calls", async () => {
  await api.getList('l1')
  expect(sent[0]?.auth).toBe('Bearer member-access-token')
})
