// The line under a field that follows another, in the Thing form, at a
// desktop width and at a phone's 390px: it sits under the field's control,
// inside the field's column, wrapping there; the control stays where a field
// without the line has its own (side by side with its neighbour on a wide
// screen), and nothing in the dialog runs off its side. Run in Chromium,
// where the kit's grid and the text's wrapping are what the user sees.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'

const api = vi.hoisted(() => ({
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  photos: vi.fn(async () => ({ items: [], limit: 20 })),
  documents: vi.fn(async () => ({ items: [], limit: 50 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { Thing } from '../../src/api/contracts'
import ThingFormModal from '../../src/components/ThingFormModal.vue'
import { thing } from '../components/thing-page-support'

const field = (id: string, name: string, follows: boolean) => ({
  id,
  name,
  type: 'text',
  unit: null,
  required: false,
  value: 'F12',
  missing: false,
  slot: null,
  follows: follows
    ? { field_id: 'f-bios', column: null, name: 'Motherboard → BIOS Version' }
    : null,
  unfollowed: false,
})
const pc = thing({
  name: 'Office PC',
  classes: [{ id: 'c-pc', name: 'PC' }],
  applied_classes: [
    {
      id: 'c-pc',
      name: 'PC',
      description: null,
      fields: [field('f-fw', 'Firmware', true), field('f-case', 'Case', false)],
    },
  ],
}) as unknown as Thing

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openForm() {
  wrapper = mount(ThingFormModal, {
    props: { show: false, thing: pc },
    attachTo: document.body,
    global: { plugins: [createPinia()] },
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

const box = (selector: string) => {
  const found = document.querySelector<HTMLElement>(selector)
  if (!found) throw new Error(`no ${selector}`)
  return found.getBoundingClientRect()
}

describe('the line under a field that follows', () => {
  for (const [width, wide] of [
    [1280, true],
    [390, false],
  ] as const) {
    it(`sits under its control, in its column, at ${width}px`, async () => {
      await page.viewport(width, 900)
      await openForm()
      const fw = box('[data-focus="field:f-fw"]')
      const input = box('[data-focus="field:f-fw"] input')
      const note = box('[data-focus="field:f-fw"] .t-field-note')
      const plain = box('[data-focus="field:f-case"] input')

      // Under the control, inside the field's column, at least one line tall.
      expect(note.top).toBeGreaterThanOrEqual(input.bottom)
      expect(note.left).toBeGreaterThanOrEqual(fw.left - 0.5)
      expect(note.right).toBeLessThanOrEqual(fw.right + 0.5)
      expect(note.height).toBeGreaterThan(10)
      // The control is as tall as a field's without the line.
      expect(input.height).toBeCloseTo(plain.height, 0)
      if (wide) {
        // Side by side: the line does not push its control below its neighbour's.
        expect(input.top).toBeCloseTo(plain.top, 0)
        expect(plain.left).toBeGreaterThan(input.right)
      } else {
        // One column: the next field starts under the line.
        expect(plain.top).toBeGreaterThan(note.bottom)
      }
      // Nothing in the dialog runs off its side.
      const dialog = document.querySelector<HTMLElement>('dialog')!
      expect(dialog.scrollWidth).toBeLessThanOrEqual(dialog.clientWidth)
      const form = document.querySelector<HTMLElement>('form.t-form')!
      expect(form.scrollWidth).toBeLessThanOrEqual(form.clientWidth)
    })
  }
})
