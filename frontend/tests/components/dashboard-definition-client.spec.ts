// What Edit as text and Edit all pages send: the digest of what they read, not
// a copy, and nothing at all when the body is longer than the server takes.
// A stub of `api` would not notice.
import { afterEach, describe, expect, it, vi } from 'vitest'

afterEach(() => {
  vi.unstubAllGlobals()
})

const PAGES = { pages: [{ id: 'home', name: 'Home', scope: 'shared', cards: [] }] }

async function client(maxBytes: number) {
  const fetchStub = vi.fn(async (url: string, init?: RequestInit) =>
    init?.method === 'PUT'
      ? new Response(JSON.stringify({ dashboards: [], last_id: null, can_add_shared: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      : new Response(JSON.stringify(url.includes('/home/') ? PAGES.pages[0] : PAGES), {
          status: 200,
          headers: {
            'Content-Type': 'application/json',
            'Definition-Digest': 'a'.repeat(64),
            'Definition-Max-Bytes': String(maxBytes),
          },
        }),
  )
  vi.stubGlobal('fetch', fetchStub)
  // The client keeps the fetch it finds when it loads.
  vi.resetModules()
  return { fetchStub, ...(await import('../../src/api/client')) }
}

describe('a dashboard definition read for editing', () => {
  it('is saved by the digest it was read with', async () => {
    const { api, fetchStub } = await client(1_000_000)

    const read = await api.editDashboardsDefinition()
    await api.saveDashboardsDefinition(read, PAGES, ['mine'])

    expect(read).toEqual({ definition: PAGES, digest: 'a'.repeat(64), maxBytes: 1_000_000 })
    const [url, init] = fetchStub.mock.calls[1] as unknown as [string, RequestInit]
    expect(url).toBe('/api/dashboards/definition')
    expect(JSON.parse(String(init.body))).toEqual({
      read_digest: 'a'.repeat(64),
      definition: PAGES,
      delete: ['mine'],
    })
  })

  it('is not sent when the body is longer than the server takes', async () => {
    // Both bodies are fewer characters than that, but more bytes: a Cyrillic
    // letter is two in UTF-8.
    const { api, fetchStub, DefinitionTooLarge } = await client(190)
    const pages = await api.editDashboardsDefinition()
    const page = await api.editDashboardDefinition('home')
    const named = { name: 'Ж'.repeat(40), cards: [] }

    await expect(api.saveDashboardsDefinition(pages, { pages: [named] }, [])).rejects.toThrow(
      DefinitionTooLarge,
    )
    await expect(api.saveDashboardDefinition('home', page, named)).rejects.toThrow(
      DefinitionTooLarge,
    )
    expect(fetchStub.mock.calls.map(([, init]) => init?.method ?? 'GET')).toEqual(['GET', 'GET'])
  })
})
