// The public suffix list is a chunk of its own: when it cannot load (offline,
// or gone after a deploy) a link names no site, and the next one tries again.
import { describe, expect, it, vi } from 'vitest'

const loads = vi.hoisted(() => ({ count: 0 }))
vi.mock('../../src/lib/publicSuffixList.dat?raw', () => {
  loads.count += 1
  if (loads.count === 1) throw new Error('offline')
  return { default: 'de\n' }
})

import { linkDomain } from '../../src/lib/links'

describe('a list that could not load', () => {
  it('names no site, and is loaded again for the next link', async () => {
    expect(await linkDomain('https://www.amazon.de/dp/B0C1')).toBeNull()
    expect(await linkDomain('https://www.amazon.de/dp/B0C1')).toBe('amazon.de')
  })
})
