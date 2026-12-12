// A field that follows another, in the Thing form, as the user types: CPU's
// Threads follows Cores. Typing 12 into Cores shows 12 in Threads at once, as
// its value (no grey 0 standing in for one); clicking into Threads changes
// nothing; typing into it stops it following, and Cores no longer moves it.
// Run in Chromium, with real keystrokes into the kit's inputs.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'

const field = (id: string, name: string, follows: unknown) => ({
  id,
  name,
  type: 'number',
  unit: null,
  required: false,
  min: 0,
  max: null,
  accepts_classes: [],
  default: null,
  follows,
  values_count: 0,
  slotted_count: 0,
})
const api = vi.hoisted(() => ({
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] as unknown[] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({ default_currency: 'EUR', default_classes: [] })),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(async (body: Record<string, unknown>) => ({ id: 't1', ...body })),
  photos: vi.fn(async () => ({ items: [], limit: 20 })),
  documents: vi.fn(async () => ({ items: [], limit: 50 })),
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

const control = (id: string) => {
  const found = document.querySelector<HTMLInputElement>(`[data-focus="field:${id}"] input`)
  if (!found) throw new Error(`no field ${id}`)
  return found
}

describe('Threads, following Cores, as Cores is typed', () => {
  it('shows the value typed into Cores, until typed into itself', async () => {
    await page.viewport(1280, 900)
    api.classes.mockResolvedValue({
      items: [
        {
          id: 'c-cpu',
          name: 'CPU',
          description: null,
          things_count: 0,
          created_at: '2026-11-25T10:00:00Z',
          updated_at: '2026-11-25T10:00:00Z',
          fields: [
            field('f-cores', 'Cores', null),
            field('f-threads', 'Threads', {
              field_id: 'f-cores',
              column: null,
              name: 'CPU → Cores',
            }),
          ],
        },
      ],
    })
    wrapper = mount(ThingFormModal, {
      props: { show: false, thing: null, initialClasses: ['c-cpu'] },
      attachTo: document.body,
      global: { plugins: [createPinia()] },
    })
    await wrapper.setProps({ show: true })
    await flushPromises()

    expect(control('f-threads').value).toBe('')
    expect(control('f-threads').placeholder).toBe('')

    await userEvent.type(control('f-cores'), '12')
    await flushPromises()
    expect(control('f-threads').value).toBe('12')

    // A click into it is no change.
    await userEvent.click(control('f-threads'))
    await userEvent.click(control('f-cores'))
    await userEvent.keyboard('{Backspace}{Backspace}16')
    await flushPromises()
    expect(control('f-threads').value).toBe('16')

    await userEvent.fill(control('f-threads'), '32')
    await userEvent.fill(control('f-cores'), '8')
    await flushPromises()
    expect(control('f-threads').value).toBe('32')
  })
})
