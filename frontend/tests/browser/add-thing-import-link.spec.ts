// The Add thing dialog of a workspace's owner offers "Import from a file"
// among its footer's actions, in the sans of Cancel and Add thing and as tall
// as they are (a link in the monospace of a count would read as a status).
// It stands apart from them: at the footer's left edge on a desktop, Cancel,
// "Add and add another" and Add thing at the right, on one line; on a phone a
// row of its own over them, Add thing across the sheet, Cancel and "Add and
// add another" sharing the row under it. Measured in Chromium with the kit's
// and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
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
  const footer = [...dialog.querySelectorAll<HTMLButtonElement>('button')]
  const look = (text: string) => {
    const button = footer.find((one) => one.textContent?.trim() === text)
    if (!button) throw new Error(`no ${text}`)
    const box = button.getBoundingClientRect()
    return {
      font: getComputedStyle(button).fontFamily,
      left: Math.round(box.left),
      right: Math.round(box.right),
      top: Math.round(box.top),
      bottom: Math.round(box.bottom),
      height: Math.round(box.height),
    }
  }
  // The form's edges are the dialog's inset, which the footer's actions keep too.
  const form = dialog.querySelector('form')!.getBoundingClientRect()
  return {
    inset: { left: Math.round(form.left), right: Math.round(form.right) },
    importing: look('Import from a file'),
    cancel: look('Cancel'),
    another: look('Add and add another'),
    add: look('Add thing'),
  }
}

it('at 1280 puts "Import from a file" at the footer\'s left edge, Cancel, "Add and add another" and Add thing at its right, on one line', async () => {
  const { inset, importing, cancel, another, add } = await openAsOwner(1280, 800)
  expect(importing.left).toBe(inset.left)
  expect(add.right).toBe(inset.right)
  expect(cancel.left - importing.right).toBeGreaterThan(100)
  expect(another.left).toBeGreaterThan(cancel.right)
  expect(add.left).toBeGreaterThan(another.right)
  expect([another.top, another.height]).toEqual([add.top, add.height])
  expect([importing.top, importing.height, importing.font]).toEqual([
    cancel.top,
    cancel.height,
    cancel.font,
  ])
  expect(add.top).toBe(cancel.top)
})

it('at 390 gives "Import from a file" a row of its own, then Add thing, then Cancel beside "Add and add another"', async () => {
  const { inset, importing, cancel, another, add } = await openAsOwner(390, 844)
  expect(importing.bottom).toBeLessThanOrEqual(add.top)
  expect([add.left, add.right]).toEqual([inset.left, inset.right])
  expect(add.bottom).toBeLessThanOrEqual(cancel.top)
  expect(another.top).toBe(cancel.top)
  expect(another.left).toBeGreaterThan(cancel.right)
  expect(another.right).toBe(inset.right)
  expect([importing.left, importing.right]).toEqual([inset.left, inset.right])
  expect([importing.height, importing.font]).toEqual([cancel.height, cancel.font])
})
