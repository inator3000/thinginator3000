import { createAuthedImages, formatBytes, PHOTO_ACCEPT } from '@inator3000/ui-kit/v2'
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

/** A file's size: the kit's formatter (1023.96 KB is "1.0 MB"), with the
 * app's English digits like its dates and prices. */
export function sizeText(bytes: number): string {
  return formatBytes(bytes, { locale: 'en-GB' })
}

export type DocumentIcon = 'pdf' | 'image' | 'text'

export function documentIcon(contentType: string): DocumentIcon {
  if (contentType === 'application/pdf') return 'pdf'
  if (contentType.startsWith('image/')) return 'image'
  return 'text'
}

/** Documents the server takes: PDFs, text and the kit's `PHOTO_ACCEPT` photos. */
export const DOCUMENT_ACCEPT = `application/pdf,text/plain,${PHOTO_ACCEPT}`
