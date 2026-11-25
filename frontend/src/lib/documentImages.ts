import type { AuthedImages } from '@inator/ui-kit/v2'

// A document's picture in the image viewer. The server proves every file's
// type at upload, refuses SVG and HTML and serves downloads with `nosniff` and
// a sandboxing CSP; this is the page's own half. A picture reaches the page
// only as an object URL of an allowlisted raster type, labelled with the type
// the document has whatever the response said, so the URL opened in a tab of
// its own is an image too. An SVG (none is stored today) is drawn onto a
// canvas through an <img>, where its scripts never run, and shown as that
// PNG: its markup never becomes a document in the app's origin. Anything else
// is refused.

/** The raster types the viewer shows as they are. */
const RASTER_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp', 'image/avif', 'image/gif'])
export const SVG_TYPE = 'image/svg+xml'
/** The longest edge an SVG is drawn at. */
const SVG_EDGE = 2048

/** The type without parameters, lower case: `image/PNG; x=1` → `image/png`. */
const bare = (type: string | null | undefined) => (type ?? '').split(';')[0]!.trim().toLowerCase()

/** A document the image viewer shows: an allowlisted raster picture or an SVG. */
export function viewerShows(contentType: string): boolean {
  const type = bare(contentType)
  return RASTER_TYPES.has(type) || type === SVG_TYPE
}

/** An SVG drawn to a PNG: through an <img> (no script runs there), at most `SVG_EDGE` long. */
export async function rasterizeSvg(svg: Blob): Promise<Blob> {
  const url = URL.createObjectURL(new Blob([svg], { type: SVG_TYPE }))
  try {
    const image = new Image()
    image.src = url
    await image.decode()
    const width = image.naturalWidth || SVG_EDGE
    const height = image.naturalHeight || SVG_EDGE
    const scale = Math.min(1, SVG_EDGE / Math.max(width, height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(width * scale))
    canvas.height = Math.max(1, Math.round(height * scale))
    const context = canvas.getContext('2d')
    if (!context) throw new Error('No canvas to draw the picture on')
    context.drawImage(image, 0, 0, canvas.width, canvas.height)
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(
        (png) => (png ? resolve(png) : reject(new Error('The picture could not be drawn'))),
        'image/png',
      ),
    )
  } finally {
    URL.revokeObjectURL(url)
  }
}

/**
 * The kit viewer's image source for documents: `fetchBlob` loads a document's
 * bytes by its URL, `typeOf` names the type the document has. Object URLs are
 * kept until `clear()`.
 */
export function documentImages(
  fetchBlob: (url: string) => Promise<Blob>,
  typeOf: (url: string) => string | null | undefined,
): AuthedImages {
  const cache = new Map<string, Promise<string>>()

  async function blob(url: string): Promise<Blob> {
    const type = bare(typeOf(url))
    if (!RASTER_TYPES.has(type) && type !== SVG_TYPE) throw new Error('Not a picture to show')
    const loaded = await fetchBlob(url)
    if (type === SVG_TYPE) return rasterizeSvg(loaded)
    return new Blob([loaded], { type })
  }

  function objectUrl(url: string): Promise<string> {
    const cached = cache.get(url)
    if (cached) return cached
    const made = blob(url).then((loaded) => URL.createObjectURL(loaded))
    cache.set(url, made)
    made.catch(() => {
      if (cache.get(url) === made) cache.delete(url)
    })
    return made
  }

  return {
    blob,
    objectUrl,
    clear() {
      for (const made of cache.values())
        void made.then((objectUrl) => URL.revokeObjectURL(objectUrl)).catch(() => {})
      cache.clear()
    },
  }
}
