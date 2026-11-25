// A document's picture reaches the page only as an image the browser decodes
// in an <img>, never as markup in the app's origin: JPEG, PNG, WebP, AVIF and
// GIF are labelled with their own type whatever the response said, an SVG is
// drawn to a PNG first (its scripts never run, and the URL the viewer holds,
// opened in a tab, is a PNG), and anything else is refused. Run in Chromium,
// where SVG, <img> and canvas behave as they do for the user.
import { expect, it } from 'vitest'
import { documentImages, rasterizeSvg } from '../../src/lib/documentImages'

declare global {
  interface Window {
    pwned?: number
  }
}

const hostile = new Blob(
  [
    `<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20" onload="window.pwned=1">
       <script>window.pwned=2</script>
       <rect width="40" height="20" fill="#e33"/>
     </svg>`,
  ],
  { type: 'image/svg+xml' },
)

async function decodes(blob: Blob) {
  const bitmap = await createImageBitmap(blob)
  const size = [bitmap.width, bitmap.height]
  bitmap.close()
  return size
}

it('draws an SVG to a PNG of its size, running none of its scripts', async () => {
  const png = await rasterizeSvg(hostile)
  expect(png.type).toBe('image/png')
  expect(await decodes(png)).toEqual([40, 20])
  expect(window.pwned).toBeUndefined()
})

it('hands the viewer a PNG for an SVG document, and its own type for a raster one', async () => {
  const served: Record<string, Blob> = {
    '/svg': hostile,
    // A response that says SVG for what the document says is a PNG: it stays a PNG.
    '/png': new Blob([await rasterizeSvg(hostile)], { type: 'image/svg+xml' }),
  }
  const types: Record<string, string> = { '/svg': 'image/svg+xml', '/png': 'image/png' }
  const images = documentImages(
    async (url) => served[url]!,
    (url) => types[url],
  )
  try {
    const url = await images.objectUrl('/svg')
    const shown = await (await fetch(url)).blob()
    expect(shown.type).toBe('image/png')
    expect(await decodes(shown)).toEqual([40, 20])

    const raster = await (await fetch(await images.objectUrl('/png'))).blob()
    expect(raster.type).toBe('image/png')
    expect(window.pwned).toBeUndefined()
  } finally {
    images.clear()
  }
})

it('refuses a document type the viewer does not show', async () => {
  const images = documentImages(
    async () => new Blob(['<p>hi</p>'], { type: 'text/html' }),
    () => 'text/html',
  )
  await expect(images.blob('/page')).rejects.toThrow()
  await expect(images.objectUrl('/page')).rejects.toThrow()
})
