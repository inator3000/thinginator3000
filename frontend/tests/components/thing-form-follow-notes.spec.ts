// The Thing form says, under a field that follows another, where its value
// comes from: on a new thing and on one still following, that changing it
// here stops following; on one where it was changed by hand, that it no
// longer follows. A field that follows nothing says nothing.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { thing } from './thing-page-support'

const BIOS = 'Motherboard → BIOS Version'
const FOLLOWING = `Follows ${BIOS}. Changing it here stops following on this thing.`
const CHANGED = `Changed by hand: no longer follows ${BIOS}.`

const source = (name: string) => ({ field_id: 'f-bios', column: null, name })
const classField = (id: string, name: string, follows: string | null) => ({
  id,
  name,
  type: 'text',
  unit: null,
  required: false,
  min: 0,
  max: null,
  accepts_classes: [],
  default: null,
  follows: follows ? source(follows) : null,
  values_count: 0,
  slotted_count: 0,
})
const thingField = (id: string, name: string, follows: string | null, unfollowed = false) => ({
  id,
  name,
  type: 'text',
  unit: null,
  required: false,
  value: '1.0',
  missing: false,
  slot: null,
  follows: follows ? source(follows) : null,
  unfollowed,
})

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR', default_classes: [] })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  photos: vi.fn(async () => ({ items: [], limit: 20 })),
  documents: vi.fn(async () => ({ items: [], limit: 50 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  setActivePinia(createPinia())
  api.classes.mockResolvedValue({
    items: [
      {
        id: 'c-pc',
        name: 'PC',
        description: null,
        things_count: 0,
        created_at: '2026-11-25T10:00:00Z',
        updated_at: '2026-11-25T10:00:00Z',
        fields: [classField('f-fw', 'Firmware', BIOS), classField('f-case', 'Case', null)],
      },
    ],
  })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openForm(props: Record<string, unknown>) {
  wrapper = mount(ThingFormModal, {
    props: { show: false, thing: null, ...props },
    attachTo: document.body,
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

function fieldNamed(label: string): HTMLElement {
  const found = [...document.body.querySelectorAll<HTMLElement>('.ik-field')].find((node) =>
    node.querySelector('.ik-field__label')?.textContent?.trim().startsWith(label),
  )
  if (!found) throw new Error(`no field ${label}`)
  return found
}

/** What the field says under its control, as its input is described by it. */
function noteOf(label: string): string {
  const input = fieldNamed(label).querySelector('input')
  const ids = input?.getAttribute('aria-describedby')?.split(' ') ?? []
  return ids
    .map((id) => document.getElementById(id)?.textContent?.trim() ?? '')
    .filter(Boolean)
    .join(' ')
}

describe('a field that follows another, in the Thing form', () => {
  it('on a new thing: says what it follows, and that changing it stops following', async () => {
    await openForm({ initialClasses: ['c-pc'] })
    expect(fieldNamed('Firmware').textContent).toContain(FOLLOWING)
    expect(noteOf('Firmware')).toBe(FOLLOWING)
    expect(noteOf('Case')).toBe('')
    expect(fieldNamed('Case').textContent).not.toContain('Follows')
  })

  it('on a thing still following, and on one where it was changed by hand', async () => {
    const pc = (unfollowed: boolean) =>
      thing({
        classes: [{ id: 'c-pc', name: 'PC' }],
        applied_classes: [
          {
            id: 'c-pc',
            name: 'PC',
            description: null,
            fields: [
              thingField('f-fw', 'Firmware', BIOS, unfollowed),
              thingField('f-case', 'Case', null),
            ],
          },
        ],
      })
    await openForm({ thing: pc(false) })
    expect(noteOf('Firmware')).toBe(FOLLOWING)
    expect(noteOf('Case')).toBe('')
    wrapper?.unmount()
    document.body.innerHTML = ''

    await openForm({ thing: pc(true) })
    expect(noteOf('Firmware')).toBe(CHANGED)
    expect(fieldNamed('Firmware').textContent).not.toContain('Changing it here')
  })

  it('a custom field of Details that follows says so too', async () => {
    await openForm({
      thing: thing({
        builtin_fields: { details: [thingField('f-rev', 'Revision', BIOS, true)], purchase: [] },
        builtin_order: { details: ['f-rev'], purchase: [] },
      }),
    })
    expect(noteOf('Revision')).toBe(CHANGED)
  })
})
