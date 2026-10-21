import { createAuthedImages, PHOTO_ACCEPT } from '@inator/ui-kit'
import { transport } from '../api/client'

// Photos answer only with the API's credentials, which an <img src> cannot
// send: the kit fetches each through the API's transport once and shows it
// through a cached object URL (`useAuthedImage(images, url)`); a large
// original is held by its viewer alone (`useOwnedObjectUrl`).
export const images = createAuthedImages(transport, { baseUrl: '/api' })

/** Forget every cached photo (sign-out, another workspace). */
export function clearImageCache() {
  images.clear()
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB']
  let value = bytes / 1024
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value >= 10 ? Math.round(value) : value.toFixed(1)} ${units[unit]}`
}

export type DocumentIcon = 'pdf' | 'image' | 'text'

export function documentIcon(contentType: string): DocumentIcon {
  if (contentType === 'application/pdf') return 'pdf'
  if (contentType.startsWith('image/')) return 'image'
  return 'text'
}

/** Documents the server takes: PDFs, text and the kit's `PHOTO_ACCEPT` photos. */
export const DOCUMENT_ACCEPT = `application/pdf,text/plain,${PHOTO_ACCEPT}`
