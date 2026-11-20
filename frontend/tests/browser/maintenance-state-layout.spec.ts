// Switching an entry between Planned and Done in the maintenance dialog
// swaps "Due on" for "Done on" and nothing else moves: the Cost field and
// the Cancel and Save buttons keep their place and size, in the centred
// dialog of a desktop (1280) and in a phone's bottom sheet (390). Measured
// in Chromium with the kit's stylesheet, to the last fraction of a pixel and
// also on screens at 1.25 and 1.875 (vitest.browser.config.ts): there the
// "optional" after "Due on" once made the field 0.2px taller than "Done on",
// and Windows at 125% showed Cost, Cancel and Save jump a pixel (Misaka).
// A new entry's Repeat row stays in both states, so the same holds with
// Repeat off and with Repeat on.
import '@inator/ui-kit/style/core.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import MaintenanceModal from '../../src/components/MaintenanceModal.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** Two frames, then every transition running (the dialog growing in) to its end. */
async function settle() {
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  for (let running = document.getAnimations(); running.length; running = document.getAnimations())
    await Promise.allSettled(running.map((animation) => animation.finished))
}

function box(el: Element | null | undefined) {
  if (!el) throw new Error('not there')
  const r = el.getBoundingClientRect()
  return [r.left, r.top, r.width, r.height]
}

/** Where Cost and the footer's buttons are, in the dialog as it stands. */
function frames() {
  const dialog = document.querySelector('dialog[open]')
  const cost = [...(dialog?.querySelectorAll('.ik-field') ?? [])].find((field) =>
    field.textContent?.trim().startsWith('Cost'),
  )
  const buttons = [...(dialog?.querySelectorAll('.ik-modal-footer button') ?? [])]
  return {
    cost: box(cost?.querySelector('input')),
    cancel: box(buttons.find((b) => b.textContent?.trim() === 'Cancel')),
    save: box(buttons.at(-1)),
  }
}

async function pick(label: 'Planned' | 'Done') {
  const option = [...document.querySelectorAll<HTMLElement>('dialog[open] [role="radio"]')].find(
    (node) => node.textContent?.trim() === label,
  )
  option?.click()
  await flushPromises()
  await settle()
}

/** A planned entry being edited: a due date, a cost and notes filled in. */
const ENTRY = {
  id: '019f0000-0000-7000-8000-000000000300',
  thing_id: '019f0000-0000-7000-8000-000000000100',
  title: 'Oil change',
  notes: 'Castrol 5W-30',
  cost: '45.00',
  currency: 'EUR',
  scheduled_on: '2026-12-01',
  done_on: null,
  skipped_on: null,
  state: 'planned',
  series_id: null,
  created_at: '2026-11-01T00:00:00Z',
  updated_at: '2026-11-01T00:00:00Z',
}

/** Turns Repeat on: Months, from the dialog's own picker. */
async function repeatMonthly() {
  const combo = document.querySelector<HTMLElement>('dialog[open] [aria-label="Repeat"]')
  combo?.click()
  await flushPromises()
  await settle()
  const option = [...document.querySelectorAll<HTMLElement>('[role="option"]')].find(
    (node) => node.textContent?.trim() === 'Months',
  )
  if (!option) throw new Error('no Months option')
  option.click()
  await flushPromises()
  await settle()
}

describe('the maintenance dialog', () => {
  for (const [shape, width, height, entry, repeat] of [
    ['new, desktop', 1280, 800, null, false],
    ['new, phone', 390, 844, null, false],
    ['new repeating, desktop', 1280, 800, null, true],
    ['new repeating, phone', 390, 844, null, true],
    ['edit, desktop', 1280, 800, ENTRY, false],
    ['edit, phone', 390, 844, ENTRY, false],
  ] as const) {
    it(`keeps Cost, Cancel and Save where they are between Planned and Done (${shape} ${width})`, async () => {
      await page.viewport(width, height)
      setActivePinia(createPinia())
      wrapper = mount(MaintenanceModal, {
        props: { show: true, thingId: ENTRY.thing_id, entry },
        attachTo: document.body,
      })
      // The kit's font (one variable face, every weight) before the first
      // measure: on a busy machine it came in between Planned and Done, and
      // Cancel was 3.75px narrower in it than in the fallback.
      await document.fonts.load('14px Inter')
      await flushPromises()
      await settle()
      if (repeat) {
        await repeatMonthly()
        expect(document.querySelector('dialog[open]')?.textContent).toContain('Count from')
      }

      const planned = frames()
      await pick('Done')
      const done = frames()
      await pick('Planned')
      const back = frames()

      expect(done, 'Done against Planned').toEqual(planned)
      expect(back, 'back to Planned').toEqual(planned)
    })
  }
})
