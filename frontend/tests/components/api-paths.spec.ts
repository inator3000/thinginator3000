// An id the router read from the address goes into a request path as one
// segment: `/things/..%2Fsettings` opens the Thing page with the id
// "../settings", and a request built from it must not reach another route.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { api, setTokensFromResponse, workspaceStore } from '../../src/api/client'

const sent: string[] = []
beforeEach(() => {
  sent.length = 0
  mocks.fetcher.mockReset()
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    sent.push(`${init?.method ?? 'GET'} ${String(input)}`)
    return Response.json({})
  })
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  setTokensFromResponse({ access_token: 'member-access-token' })
})
afterEach(() => sessionStorage.clear())

it('keeps a slash in an id inside its own segment', async () => {
  await api.getThing('../settings')
  await api.deleteThing('../lists/019f0000-0000-7000-8000-000000000001')
  await api.removeListItem('l1', '../../things/t1')
  expect(sent).toEqual([
    'GET /api/things/..%2Fsettings',
    'DELETE /api/things/..%2Flists%2F019f0000-0000-7000-8000-000000000001',
    'DELETE /api/lists/l1/items/..%2F..%2Fthings%2Ft1',
  ])
})

it('sends nothing for an id that is a dot segment or empty', async () => {
  await expect(api.deleteThing('..')).rejects.toThrow()
  await expect(api.deleteList('.')).rejects.toThrow()
  await expect(api.getThing('')).rejects.toThrow()
  expect(sent).toEqual([])
})

it('sends the count a delete was confirmed on with the policy that deletes them', async () => {
  await api.deleteThing('019f0000-0000-7000-8000-000000000001', 'delete_subtree', 3)
  await api.deleteThing('019f0000-0000-7000-8000-000000000002', 'move_to_parent', 3)
  await api.deleteClass('019f0000-0000-7000-8000-0000000000c1', 2)
  await api.deleteClass('019f0000-0000-7000-8000-0000000000c2', 0)
  expect(sent).toEqual([
    'DELETE /api/things/019f0000-0000-7000-8000-000000000001?children=delete_subtree&expected_descendants=3',
    'DELETE /api/things/019f0000-0000-7000-8000-000000000002?children=move_to_parent',
    'DELETE /api/classes/019f0000-0000-7000-8000-0000000000c1?detach=true&expected_things=2',
    'DELETE /api/classes/019f0000-0000-7000-8000-0000000000c2',
  ])
})

it('still sends an ordinary id and a query as before', async () => {
  await api.deleteThing('019f0000-0000-7000-8000-000000000001', 'move_to_parent')
  expect(sent).toEqual([
    'DELETE /api/things/019f0000-0000-7000-8000-000000000001?children=move_to_parent',
  ])
})
