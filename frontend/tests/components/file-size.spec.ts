// File sizes on photos, documents and imports carry over at a unit boundary
// (audit E8: the app's own formatter showed 1048575 bytes as "1024 KB").
import { describe, expect, it } from 'vitest'
import { sizeText } from '../../src/lib/files'

describe('a file size', () => {
  it('moves to the next unit when the rounded value reaches it', () => {
    expect(sizeText(1048575)).toBe('1.0 MB')
    expect(sizeText(1073741000)).toBe('1.0 GB')
  })

  it('keeps one decimal above bytes and whole bytes below', () => {
    expect(sizeText(532)).toBe('532 B')
    expect(sizeText(10239)).toBe('10.0 KB')
    expect(sizeText(10342)).toBe('10.1 KB')
  })
})
