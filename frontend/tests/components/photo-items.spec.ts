// The photos API's photo as the kit's viewer pages through it.
import { describe, expect, it } from 'vitest'
import type { Photo } from '../../src/api/contracts'
import { photoViewerItems } from '../../src/lib/photos'

const THING = '019f0000-0000-7000-8000-0000000000c1'

function photo(id: string, extra: Partial<Photo> = {}): Photo {
  return {
    id,
    thing_id: THING,
    name: `${id}.jpg`,
    content_type: 'image/jpeg',
    size_bytes: 2_400_000,
    width: 3000,
    height: 4000,
    is_cover: false,
    thumbnail_url: `/api/things/${THING}/photos/${id}/thumbnail`,
    original_url: `/api/things/${THING}/photos/${id}/original`,
    created_at: '2026-10-19T10:00:00Z',
    ...extra,
  }
}

describe('photoViewerItems', () => {
  it('pages through thumbnails first and originals after, named by the file', () => {
    const [first, second] = photoViewerItems([photo('a'), photo('b')], 'Steam Deck')
    expect(first).toEqual({
      id: 'a',
      previewUrl: `/api/things/${THING}/photos/a/thumbnail`,
      originalUrl: `/api/things/${THING}/photos/a/original`,
      title: 'a.jpg',
      meta: ['3000×4000 · 2.3 MB'],
      alt: 'Steam Deck, photo 1',
    })
    expect(second.alt).toBe('Steam Deck, photo 2')
  })

  it('gives the weight alone when the pixel size is unknown', () => {
    const [item] = photoViewerItems(
      [photo('a', { width: null, height: null, size_bytes: 512 })],
      'X',
    )
    expect(item.meta).toEqual(['512 B'])
  })
})
