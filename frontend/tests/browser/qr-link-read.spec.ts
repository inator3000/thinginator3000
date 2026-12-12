// A label's QR code as a phone sees it: the PNG the QR dialog downloads,
// small and a little blurred, read by the scanner's own decoder (Chromium on
// Linux has no native one, so the fallback the Scan page uses on iOS reads
// it), opens the label in the right workspace: today's link with its
// workspace in the path, the link without one, and a printed label's old one.
import { createCodeDetector, qrPng } from '@inator3000/ui-kit/codes'
import { expect, it } from 'vitest'
import { readScannedCode } from '../../src/lib/thingCodes'

const HOST = 'https://thinginator3000.home.arpa'
const WS = '019a8c3e-5b7d-7c21-9f4e-2d6b8a1c0e53'

// The code drawn at 2px a module, blurred and set in a larger grey frame,
// about what a phone's frame holds at arm's length.
async function asPhoneSees(link: string): Promise<HTMLCanvasElement> {
  const image = await createImageBitmap(await qrPng(link, { scale: 2 }))
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = image.width * 3
  const context = canvas.getContext('2d')!
  context.fillStyle = '#bbb'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.filter = 'blur(0.6px)'
  context.drawImage(image, image.width, image.width)
  return canvas
}

it.each([
  ['with its workspace', `${HOST}/A/${WS}/000-042`.toUpperCase(), WS],
  ['without a workspace', `${HOST}/A/000-042`.toUpperCase(), null],
  ['a printed label’s old link', `${HOST}/a/000-042?workspace=${WS}`, WS],
])('reads the link %s and opens its label there', async (_name, link, workspace) => {
  const detector = await createCodeDetector({ formats: ['qr_code'] })
  const [code] = await detector.detect(await asPhoneSees(link))
  expect(code?.value).toBe(link)
  expect(readScannedCode(code!.value, HOST)).toEqual({
    kind: 'asset',
    assetId: 42,
    workspace,
    to: workspace ? `/a/000-042?workspace=${workspace}` : '/a/000-042',
  })
})
