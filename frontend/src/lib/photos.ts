import type { PhotoViewerItem } from '@inator3000/ui-kit/v2'
import type { Photo } from '../api/contracts'
import { sizeText } from './files'

// The name says nothing a reader needs (files are named by the camera); the
// alt text says whose photo it is and which.
export function photoLabel(thingName: string, place: number) {
  return `${thingName}, photo ${place}`
}

/**
 * A Thing's photos as the kit's viewer pages through them, in the card's
 * order: the thumbnail paints first, the original replaces it, and the info
 * gives the file name, its pixel size and its weight.
 */
export function photoViewerItems(photos: readonly Photo[], thingName: string): PhotoViewerItem[] {
  return photos.map((photo, index) => ({
    id: photo.id,
    previewUrl: photo.thumbnail_url,
    originalUrl: photo.original_url,
    title: photo.name,
    meta: [
      [
        photo.width && photo.height ? `${photo.width}×${photo.height}` : '',
        sizeText(photo.size_bytes),
      ]
        .filter(Boolean)
        .join(' · '),
    ],
    alt: photoLabel(thingName, index + 1),
  }))
}

/** Whether a photo as the browser decoded it is square, give or take 2%: a
 * square one fills a Thing's thumbnail edge to edge, any other shape shows
 * whole inside its frame. */
export function isSquarePhoto(image: HTMLImageElement): boolean {
  const { naturalWidth: w, naturalHeight: h } = image
  return w > 0 && h > 0 && Math.abs(w - h) <= Math.max(w, h) * 0.02
}
