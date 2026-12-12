// A Thing's photo opens in the kit's viewer on the page's own background
// colour, around the photo on a desktop and behind it on a phone, not the
// kit's near-black; its controls keep a border that stands out on it.
// Read off the colours Chromium computes with the app's stylesheets.
import '@inator3000/ui-kit/style/core.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/modals.css'
import { PhotoViewer, type PhotoViewerItem } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  await page.viewport(800, 600)
})

const PIXEL =
  'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
const items: PhotoViewerItem[] = [1, 2].map((n) => ({
  id: `p${n}`,
  previewUrl: PIXEL,
  thumbnailUrl: PIXEL,
  originalUrl: PIXEL,
  title: `photo ${n}.png`,
}))

/** What the page itself is painted with. */
const pageColour = () => {
  const probe = document.createElement('div')
  probe.style.background = 'var(--color-surface-0)'
  document.body.append(probe)
  const colour = getComputedStyle(probe).backgroundColor
  probe.remove()
  return colour
}

async function openViewer() {
  wrapper = mount(() => h(PhotoViewer, { items, index: 0, label: 'Photos of Desk PC' }), {
    attachTo: document.body,
  })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  return document.querySelector<HTMLElement>('dialog.ik-photo-viewer')!
}

it('shows the photo on the page background on a desktop', async () => {
  const viewer = await openViewer()
  expect(viewer.classList.contains('ik-photo-viewer--phone')).toBe(false)
  const panel = viewer.querySelector<HTMLElement>('.ik-photo-viewer__panel')!
  expect(pageColour()).toBe('rgb(19, 19, 22)')
  expect(getComputedStyle(panel).backgroundColor).toBe(pageColour())
  // The close button and the arrows keep their own outline on it.
  const close = viewer.querySelector<HTMLElement>('button[aria-label="Close"]')!
  expect(close).not.toBeNull()
  const bar = close.closest<HTMLElement>('.ik-photo-viewer__bar')!
  expect(getComputedStyle(bar).borderTopColor).not.toBe(pageColour())
})

it('shows the photo on the page background on a phone', async () => {
  await page.viewport(390, 844)
  const viewer = await openViewer()
  expect(viewer.classList.contains('ik-photo-viewer--phone')).toBe(true)
  const stage = viewer.querySelector<HTMLElement>('.ik-photo-viewer__stage')!
  expect(getComputedStyle(stage).backgroundColor).toBe(pageColour())
})
