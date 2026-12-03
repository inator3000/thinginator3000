// A Thing left unnamed is named by its class's name template: the add form's
// Name field is not required, and its placeholder is the name Save would give,
// kept up to date as the fields change, with an "Auto" hint
// (docs/reference/name-templates.md).
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const field = (id: string, name: string, type: string, value: string | null) => ({
  id,
  name,
  type,
  unit: null,
  required: false,
  min: 0,
  max: type === 'item' ? 1 : null,
  accepts_classes: [],
  default: value,
  follows: null,
  values_count: 0,
  slotted_count: 0,
})
const klass = (id: string, name: string, fields: unknown[]) => ({
  id,
  name,
  description: null,
  things_count: 0,
  created_at: '2026-11-25T10:00:00Z',
  updated_at: '2026-11-25T10:00:00Z',
  fields,
})

const api = vi.hoisted(() => ({
  settings: vi.fn(),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(),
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

beforeEach(() => {
  setActivePinia(createPinia())
  api.settings.mockResolvedValue({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
    default_classes: [{ id: 'c-hdd', name: 'HDD' }],
  })
  api.classes.mockResolvedValue({
    items: [
      {
        ...klass('c-hdd', 'HDD', [
          { ...field('f-size', 'Capacity', 'number', null), unit: 'TB' },
          field('f-speed', 'Speed', 'text', null),
        ]),
        name_template: '{class} {maker} {model} {capacity}',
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

async function openForm(props: Record<string, unknown> = {}) {
  wrapper = mount(ThingFormModal, {
    props: { show: false, thing: null, ...props },
    attachTo: document.body,
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

async function type(input: HTMLInputElement | null | undefined, value: string) {
  if (!input) throw new Error('no such input')
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

function inputNear(label: string): HTMLInputElement | null | undefined {
  const found = [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  return found?.querySelector('input')
}

function button(label: string): HTMLButtonElement | undefined {
  return [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === label,
  )
}

async function save() {
  button('Add thing')?.click()
  await flushPromises()
}

const sent = () => api.createThing.mock.calls[0]?.[0] as Record<string, unknown>

function nameInput(): HTMLInputElement {
  return document.querySelector<HTMLInputElement>('[data-testid="thing-name"]')!
}

describe('the name a thing left unnamed gets', () => {
  it('is the placeholder, follows the fields, and Save sends no name', async () => {
    await openForm()
    expect(nameInput().placeholder).toBe('Untitled HDD')
    expect(nameInput().closest('.ik-field')?.textContent).toContain('Auto')
    await type(inputNear('Manufacturer'), 'WD')
    await type(inputNear('Model'), 'Red')
    await type(inputNear('Capacity'), '4')
    expect(nameInput().placeholder).toBe('HDD WD Red 4 TB')
    await save()
    expect(sent()).toMatchObject({ name: null, manufacturer: 'WD', class_ids: ['c-hdd'] })
  })

  it('is kept as typed, and the hint says how to go back to automatic', async () => {
    await openForm()
    await type(nameInput(), 'Backup disk')
    expect(nameInput().closest('.ik-field')?.textContent).toContain(
      'Clear it to name it from its class',
    )
    await save()
    expect(sent()).toMatchObject({ name: 'Backup disk' })
  })
})
