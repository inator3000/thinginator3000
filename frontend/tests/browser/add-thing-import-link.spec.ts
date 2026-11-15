// The Add thing dialog of a workspace's owner offers "Import from a file"
// among its footer's actions: in the sans of Cancel and Add thing, as tall
// as they are, on their line (a link in the footer's monospace meta text,
// smaller than its neighbours, would read as a status). Measured in
// Chromium with the kit's and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'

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

import ThingFormModal from '../../src/components/ThingFormModal.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

it('puts "Import from a file" on the footer line with Cancel and Add thing, in their type and height', async () => {
  wrapper = mount(ThingFormModal, {
    props: { show: true, canImport: true },
    attachTo: document.body,
    global: { plugins: [createPinia()] },
  })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  const footer = [...document.querySelectorAll<HTMLButtonElement>('dialog[open] button')]
  const byText = (text: string) => {
    const found = footer.find((one) => one.textContent?.trim() === text)
    if (!found) throw new Error(`no ${text}`)
    return found
  }
  const look = (button: HTMLElement) => {
    const box = button.getBoundingClientRect()
    return {
      font: getComputedStyle(button).fontFamily,
      height: Math.round(box.height),
      middle: Math.round(box.top + box.height / 2),
    }
  }
  const importing = look(byText('Import from a file'))
  const cancel = look(byText('Cancel'))
  expect(importing).toEqual(cancel)
  expect(look(byText('Add thing')).middle).toBe(cancel.middle)
})
