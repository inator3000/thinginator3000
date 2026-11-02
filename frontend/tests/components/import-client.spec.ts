// Where the client sends an export: a stub of `api` would not notice.
import { afterEach, describe, expect, it, vi } from 'vitest'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('the import uploads', () => {
  it.each([
    [
      'uploadThinginatorExport',
      '/api/imports/thinginator?name=%D0%BF%D0%BE%D0%B4%D0%B0%D1%80%D1%83%D0%BD%D0%BE%D0%BA.zip',
    ],
    [
      'uploadHomeboxExport',
      '/api/imports/homebox?name=%D0%BF%D0%BE%D0%B4%D0%B0%D1%80%D1%83%D0%BD%D0%BE%D0%BA.zip',
    ],
  ] as const)('%s posts the file to its own route', async (method, url) => {
    const fetchStub = vi.fn(
      async () =>
        new Response(JSON.stringify({ id: 'x' }), {
          status: 201,
          headers: { 'Content-Type': 'application/json' },
        }),
    )
    vi.stubGlobal('fetch', fetchStub)
    // The client keeps the fetch it finds when it loads.
    vi.resetModules()
    const { api } = await import('../../src/api/client')
    const file = new File(['PK'], 'подарунок.zip', { type: 'application/zip' })

    await api[method](file)

    const [called, init] = fetchStub.mock.calls[0] as unknown as [string, RequestInit]
    expect(called).toBe(url)
    expect(init.method).toBe('POST')
    expect(init.body).toBe(file)
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/zip')
  })
})
