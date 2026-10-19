import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, ref } from 'vue'

// The real API client fetches the bytes; only the network under it is replaced.
const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { useOwnedObjectUrl } from '../../src/lib/files'

let created: string[]
let revoked: string[]

beforeEach(() => {
  created = []
  revoked = []
  mocks.fetcher.mockImplementation(
    async () =>
      new Response(new Blob(['jpeg bytes']), { headers: { 'content-type': 'image/jpeg' } }),
  )
  vi.spyOn(URL, 'createObjectURL').mockImplementation(() => {
    const url = `blob:original-${created.length}`
    created.push(url)
    return url
  })
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation((url) => {
    revoked.push(url)
  })
})

afterEach(() => {
  mocks.fetcher.mockReset()
})

describe('a photo original shown in the lightbox', () => {
  it('is released when the lightbox moves to another photo and when it closes', async () => {
    const scope = effectScope()
    const url = ref<string | null>('/api/things/t/photos/a/original')
    const src = scope.run(() => useOwnedObjectUrl(url))!
    await flushPromises()
    expect(src.value).toBe('blob:original-0')

    url.value = '/api/things/t/photos/b/original'
    await flushPromises()
    expect(revoked).toEqual(['blob:original-0'])
    expect(src.value).toBe('blob:original-1')

    url.value = null
    await flushPromises()
    expect(revoked).toEqual(['blob:original-0', 'blob:original-1'])
    expect(src.value).toBe('')

    url.value = '/api/things/t/photos/c/original'
    await flushPromises()
    scope.stop()
    expect(revoked).toEqual(['blob:original-0', 'blob:original-1', 'blob:original-2'])
  })

  it('never shows a slow earlier photo after the lightbox moved on', async () => {
    let finishFirst: (response: Response) => void = () => {}
    mocks.fetcher
      .mockImplementationOnce(() => new Promise<Response>((resolve) => (finishFirst = resolve)))
      .mockImplementationOnce(async () => new Response(new Blob(['second'])))
    const scope = effectScope()
    const url = ref<string | null>('/api/things/t/photos/a/original')
    const src = scope.run(() => useOwnedObjectUrl(url))!
    url.value = '/api/things/t/photos/b/original'
    await flushPromises()
    finishFirst(new Response(new Blob(['first'])))
    await flushPromises()
    expect(src.value).toBe(created.at(-1))
    expect(created).toHaveLength(1)
    scope.stop()
  })
})
