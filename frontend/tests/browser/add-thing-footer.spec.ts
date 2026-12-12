// The Add thing dialog keeps its footer to one row on a phone, where the
// keyboard takes half the screen: "Add another" and Add thing side by side,
// no Cancel (the ×, a swipe down and Esc close the sheet). "Import from a
// file" is an icon button in the header beside the ×, named for a screen
// reader and by a tooltip, and still opens the import. A desktop keeps
// Cancel, "Add and add another" and Add thing in its footer's row. Measured
// in Chromium with the kit's and the app's styles.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'

const api = vi.hoisted(() => ({
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  nextAssetId: vi.fn(async () => ({ label: null })),
  placeTree: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ThingFormModal from '../../src/components/ThingFormModal.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function openAsOwner(width: number, height: number) {
  await page.viewport(width, height)
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  wrapper = mount(ThingFormModal, {
    props: { show: true },
    attachTo: document.body,
    global: { plugins: [createPinia()] },
  })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 400))
  const dialog = document.querySelector<HTMLElement>('dialog[open]')
  if (!dialog) throw new Error('no dialog')
  const footer = dialog.querySelector<HTMLElement>('.ik-modal__footer')!
  const header = dialog.querySelector<HTMLElement>('.ik-modal__header')!
  const box = (one: Element) => {
    const rect = one.getBoundingClientRect()
    return {
      left: Math.round(rect.left),
      right: Math.round(rect.right),
      top: Math.round(rect.top),
      height: Math.round(rect.height),
    }
  }
  const buttons = [...footer.querySelectorAll<HTMLButtonElement>('button')].map((one) => ({
    text: one.textContent?.trim(),
    name: one.getAttribute('aria-label') ?? one.textContent?.trim(),
    ...box(one),
  }))
  const importing = [...dialog.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.getAttribute('aria-label') === 'Import from a file',
  )
  return { dialog, header, footer, buttons, importing, box }
}

it('at 390 by a keyboard-high screen, the footer is one row: "Add another" and Add thing, no Cancel', async () => {
  const { buttons, footer, box } = await openAsOwner(390, 500)
  expect(buttons.map((one) => one.text)).toEqual(['Add another', 'Add thing'])
  // Its whole name for a screen reader and the tooltip.
  expect(buttons[0].name).toBe('Add and add another')
  const [another, add] = buttons
  expect(another.top).toBe(add.top)
  expect(another.right).toBeLessThan(add.left)
  // One 44px row and the sheet's padding, not three rows.
  expect(box(footer).height).toBeLessThan(100)
})

it('at 360, the two still share the row', async () => {
  const { buttons } = await openAsOwner(360, 500)
  expect(buttons.map((one) => one.text)).toEqual(['Add another', 'Add thing'])
  expect(buttons[0].top).toBe(buttons[1].top)
})

it('at 390, "Import from a file" is an icon button in the header, out of the footer, and opens the import', async () => {
  const { header, footer, importing, dialog } = await openAsOwner(390, 500)
  expect(importing).toBeTruthy()
  expect(header.contains(importing!)).toBe(true)
  expect(footer.contains(importing!)).toBe(false)
  expect(importing!.title).toBe('Import from a file')
  // On the title's line, before the ×.
  const close = header.querySelector<HTMLButtonElement>('button[aria-label="Close"]')!
  expect(importing!.getBoundingClientRect().right).toBeLessThanOrEqual(
    close.getBoundingClientRect().left,
  )
  importing!.click()
  await flushPromises()
  await expect
    .poll(() => document.querySelector('dialog[open]')?.textContent ?? '')
    .toContain('What do you import?')
  expect(dialog.hasAttribute('open')).toBe(false)
})

it('at 1280, Cancel, "Add and add another" and Add thing share the footer\'s row, Import in the header', async () => {
  const { buttons, header, importing } = await openAsOwner(1280, 800)
  expect(buttons.map((one) => one.text)).toEqual(['Cancel', 'Add and add another', 'Add thing'])
  const [cancel, another, add] = buttons
  expect(new Set(buttons.map((one) => one.top)).size).toBe(1)
  expect(cancel.right).toBeLessThan(another.left)
  expect(another.right).toBeLessThan(add.left)
  expect(header.contains(importing!)).toBe(true)
})
