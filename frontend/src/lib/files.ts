import { onScopeDispose, ref, watch, type Ref } from 'vue'
import { api } from '../api/client'

// Photos answer only with the API's credentials, which an <img src> cannot
// send: each is fetched once as a blob and shown through an object URL. A
// file never changes under its URL, so the URL is the cache key; the oldest
// entries are released once the cache holds more than it should.
const MAX_CACHED = 240
const cache = new Map<string, Promise<string>>()

function release(url: string) {
  const entry = cache.get(url)
  cache.delete(url)
  void entry?.then((objectUrl) => URL.revokeObjectURL(objectUrl)).catch(() => {})
}

function objectUrlFor(url: string): Promise<string> {
  const cached = cache.get(url)
  if (cached) {
    // Most recently used goes last.
    cache.delete(url)
    cache.set(url, cached)
    return cached
  }
  const loading = api.fileBlob(url).then((blob) => URL.createObjectURL(blob))
  cache.set(url, loading)
  loading.catch(() => cache.delete(url))
  while (cache.size > MAX_CACHED) {
    const oldest = cache.keys().next().value
    if (oldest === undefined) break
    release(oldest)
  }
  return loading
}

/** Forget every cached photo (sign-out, another workspace). */
export function clearImageCache() {
  for (const url of [...cache.keys()]) release(url)
}

/** An object URL for an authenticated image URL, or '' until it has loaded. */
export function useAuthedImage(url: Ref<string | null | undefined>): Ref<string> {
  const src = ref('')
  let current = 0
  watch(
    url,
    (next) => {
      const ticket = ++current
      src.value = ''
      if (!next) return
      objectUrlFor(next).then(
        (objectUrl) => {
          if (ticket === current) src.value = objectUrl
        },
        () => {},
      )
    },
    { immediate: true },
  )
  onScopeDispose(() => {
    current += 1
  })
  return src
}

/**
 * An object URL for one large file (a photo's original), owned by the caller's
 * scope instead of the cache: it is released as soon as the URL changes or the
 * scope ends, so paging through originals never piles them up in the tab.
 */
export function useOwnedObjectUrl(url: Ref<string | null | undefined>): Ref<string> {
  const src = ref('')
  let current = 0
  const releaseCurrent = () => {
    if (src.value) URL.revokeObjectURL(src.value)
    src.value = ''
  }
  watch(
    url,
    (next) => {
      const ticket = ++current
      releaseCurrent()
      if (!next) return
      api.fileBlob(next).then(
        (blob) => {
          if (ticket === current) src.value = URL.createObjectURL(blob)
        },
        () => {},
      )
    },
    { immediate: true },
  )
  onScopeDispose(() => {
    current += 1
    releaseCurrent()
  })
  return src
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

/** Photos the server takes; HEIC phones convert to JPEG when they upload. */
export const PHOTO_ACCEPT = 'image/jpeg,image/png,image/webp,image/avif'
export const DOCUMENT_ACCEPT = `application/pdf,text/plain,${PHOTO_ACCEPT}`
