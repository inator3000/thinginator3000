// The asset label chip in the Thing header: a tap copies the label and says
// so through the kit's v2 toasts (one toast column on the page), and says
// when the clipboard refused.
import { flushPromises, mount } from '@vue/test-utils'
import { clearToasts, Toaster } from '@inator3000/ui-kit/v2'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import AssetIdChip from '../../src/components/AssetIdChip.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
  vi.restoreAllMocks()
})

function open(writeText: (text: string) => Promise<void>) {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  wrapper = mount(() => [h(AssetIdChip, { label: '000-005' }), h(Toaster)], {
    attachTo: document.body,
    global: { stubs: { transition: false } },
  })
  return document.body.querySelector<HTMLButtonElement>('button.t-asset')
}

const toastTexts = () =>
  [...document.body.querySelectorAll('.ik-toast__text')].map((el) => el.textContent?.trim())

describe('the asset label chip', () => {
  it('shows the label, names itself for a screen reader, and copies on a tap with a success toast', async () => {
    const writeText = vi.fn(async () => {})
    const chip = open(writeText)
    expect(chip?.textContent?.trim()).toBe('000-005')
    expect(chip?.getAttribute('aria-label')).toBe('Copy Asset ID: 000-005')
    chip?.click()
    await flushPromises()
    expect(writeText).toHaveBeenCalledWith('000-005')
    expect(toastTexts()).toEqual(['Asset ID copied'])
    expect(document.body.querySelector('.ik-toast')?.getAttribute('role')).toBe('status')
  })

  it('says when the clipboard refused', async () => {
    const chip = open(async () => {
      throw new Error('denied')
    })
    chip?.click()
    await flushPromises()
    expect(toastTexts()).toEqual(['Copy failed'])
    expect(document.body.querySelector('.ik-toast')?.getAttribute('role')).toBe('alert')
  })
})
