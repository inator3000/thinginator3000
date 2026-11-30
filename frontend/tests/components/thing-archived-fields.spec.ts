// A Thing's archived values: folded under one quiet "Archived fields (N)"
// line; opened, each reads name → value with when and why, Restore where a
// field of the Thing takes it back (asking first when that field holds a
// value), Delete after a confirm. History says what was archived and restored.
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import type { ArchivedValue, Thing } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  restoreArchivedValue: vi.fn(),
  deleteArchivedValue: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingArchivedFields from '../../src/components/ThingArchivedFields.vue'
import { describeEvent } from '../../src/lib/thingEvents'

const DISK = '019f0000-0000-7000-8000-0000000000d1'

function archived(over: Partial<ArchivedValue>): ArchivedValue {
  return {
    id: '019f0000-0000-7000-8000-00000000a001',
    class_name: 'HDD',
    field_name: 'Capacity',
    type: 'number',
    unit: 'GB',
    value: '500',
    reason: 'class_removed',
    archived_at: '2026-11-30T10:00:00Z',
    restore: null,
    ...over,
  }
}

function thing(values: ArchivedValue[]): Thing {
  return { id: DISK, name: 'Disk A', archived_values: values } as unknown as Thing
}

let wrapper: ReturnType<typeof mount> | null = null
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

function show(values: ArchivedValue[]) {
  const changed = vi.fn()
  wrapper = mount(
    {
      render: () => [
        h(ThingArchivedFields, { thing: thing(values), onChanged: changed }),
        h(ConfirmHost),
      ],
    },
    { attachTo: document.body },
  )
  return changed
}

const button = (label: string) =>
  [...document.body.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === label,
  )

describe('the Archived fields section', () => {
  it('is not there without archived values', () => {
    show([])
    expect(document.body.textContent).not.toContain('Archived fields')
  })

  it('stays folded until opened, then says each value with when and why', async () => {
    show([
      archived({}),
      archived({
        id: '019f0000-0000-7000-8000-00000000a002',
        field_name: 'Interface',
        type: 'text',
        unit: null,
        value: 'SATA',
        reason: 'field_deleted',
      }),
      archived({
        id: '019f0000-0000-7000-8000-00000000a003',
        field_name: 'Spun down',
        type: 'boolean',
        unit: null,
        value: 'true',
        reason: 'type_changed',
      }),
    ])
    const toggle = button('Archived fields (3)')
    expect(toggle?.getAttribute('aria-expanded')).toBe('false')
    expect(document.body.textContent).not.toContain('500 GB')
    toggle?.click()
    await flushPromises()
    const text = document.body.textContent ?? ''
    expect(text).toContain('Capacity → 500 GB')
    expect(text).toContain('class HDD removed')
    expect(text).toContain('Interface → SATA')
    expect(text).toContain('field Interface deleted')
    expect(text).toContain('Spun down → Yes')
    expect(text).toContain('type changed')
    // None has a field of the Thing that takes it back: Delete only.
    expect(button('Restore')).toBeUndefined()
    expect(button('Delete')).toBeDefined()
  })

  it('restores into the matching field, asking first when that field holds a value', async () => {
    const restored = thing([])
    api.restoreArchivedValue.mockResolvedValue(restored)
    const changed = show([
      archived({
        restore: {
          class_id: '019f0000-0000-7000-8000-0000000000c2',
          class_name: 'SSD',
          field_id: '019f0000-0000-7000-8000-0000000000f2',
          field_name: 'Capacity',
          current: '250',
        },
      }),
    ])
    button('Archived fields (1)')?.click()
    await flushPromises()
    button('Restore')?.click()
    await flushPromises()
    expect(document.body.textContent).toContain('SSD · Capacity holds 250 now')
    expect(api.restoreArchivedValue).not.toHaveBeenCalled()
    const confirm = [...document.body.querySelectorAll<HTMLButtonElement>('dialog[open] button')]
      .filter((one) => one.textContent?.trim() === 'Restore')
      .at(-1)
    confirm?.click()
    await flushPromises()
    expect(api.restoreArchivedValue).toHaveBeenCalledWith(
      DISK,
      '019f0000-0000-7000-8000-00000000a001',
    )
    expect(changed).toHaveBeenCalledWith(restored)
  })

  it('deletes one only once confirmed', async () => {
    api.deleteArchivedValue.mockResolvedValue(thing([]))
    show([archived({})])
    button('Archived fields (1)')?.click()
    await flushPromises()
    button('Delete')?.click()
    await flushPromises()
    expect(document.body.textContent).toContain('Delete archived Capacity?')
    expect(api.deleteArchivedValue).not.toHaveBeenCalled()
    const confirm = [...document.body.querySelectorAll<HTMLButtonElement>('dialog[open] button')]
      .filter((one) => one.textContent?.trim() === 'Delete')
      .at(-1)
    confirm?.click()
    await flushPromises()
    expect(api.deleteArchivedValue).toHaveBeenCalledWith(
      DISK,
      '019f0000-0000-7000-8000-00000000a001',
    )
  })
})

describe('archived values in History', () => {
  const entry = (event_type: string, payload: Record<string, unknown>) => ({
    event_type,
    payload,
  })
  const hdd = { id: '019f0000-0000-7000-8000-0000000000c1', name: 'HDD' }

  it('says a removed class kept its values archived', () => {
    const view = describeEvent(
      entry('class_removed', {
        class: hdd,
        dropped_values: 0,
        archived_values: 2,
        cleared_slots: 0,
      }),
    )
    expect(view.title).toBe('No longer a HDD')
    expect(view.meta).toBe('2 values archived')
  })

  it('says what a type change archived and what came back', () => {
    const values = [{ field: 'Serviced', value: 'last spring', type: 'text' }]
    const archivedView = describeEvent(
      entry('values_archived', { class: hdd, values, reason: 'type_changed' }),
    )
    expect(archivedView.title).toBe('Archived Serviced: last spring')
    expect(archivedView.meta).toBe('HDD · type changed')
    const restoredView = describeEvent(
      entry('values_restored', { class: hdd, values, reason: 'class_applied' }),
    )
    expect(restoredView.title).toBe('Restored Serviced: last spring')
    expect(restoredView.meta).toBe('HDD · brought back from the archive')
  })

  it('names the archived fields of a field delete apart from those dropped', () => {
    const view = describeEvent(
      entry('class_fields_removed', {
        class: hdd,
        dropped_values: ['Capacity', 'Old'],
        archived_values: ['Capacity'],
      }),
    )
    expect(view.meta).toBe('archived Capacity · dropped Old')
  })
})
