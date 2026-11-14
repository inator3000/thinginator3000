// One field of a class in its editor, on the kit's v2 controls: the type
// picker resets what the other type kept, a cleared Required count stays
// empty in the field and saves as 0, and Accepts stores the class id.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import ClassFieldRow from '../../src/components/ClassFieldRow.vue'
import { classPayload, emptyField, type FieldDraft } from '../../src/lib/classes'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const ACCEPTS = [
  { label: 'Memory module', value: 'cls-ram' },
  { label: 'Drive', value: 'cls-drive' },
]

function open(start: Partial<FieldDraft> = {}) {
  const field = ref<FieldDraft>({ ...emptyField(), name: 'Slot', ...start })
  const host = defineComponent({
    render: () =>
      h(ClassFieldRow, {
        field: field.value,
        'onUpdate:field': (value: FieldDraft) => (field.value = value),
        index: 0,
        count: 1,
        acceptsOptions: ACCEPTS,
      }),
  })
  wrapper = mount(host, { attachTo: document.body })
  return field
}

function control<T extends HTMLElement>(label: string): T {
  const node = document.body.querySelector<T>(`[aria-label="${label}"]`)
  if (!node) throw new Error(`no ${label}`)
  return node
}

async function enter(node: HTMLInputElement, value: string) {
  node.value = value
  node.dispatchEvent(new Event('input'))
  await flushPromises()
}

/** Picks the row of a native select by what it says, as a user would. */
async function choose(select: HTMLSelectElement, label: string) {
  const row = [...select.options].find((option) => option.text === label)
  if (!row) throw new Error(`no ${label} choice`)
  select.value = row.value
  select.dispatchEvent(new Event('change'))
  await flushPromises()
}

describe('a class field row', () => {
  it('switching to an item slot drops the unit and the required flag', async () => {
    const field = open({ type: 'number', unit: 'GB', required: true })
    expect(document.body.textContent).toContain('number · GB · required')
    await choose(control<HTMLSelectElement>('Field 1 type'), 'Item slot')
    expect(field.value.type).toBe('item')
    expect(field.value.unit).toBe('')
    expect(field.value.required).toBe(false)
    expect(control<HTMLInputElement>('Required count').value).toBe('0')
    expect(document.body.textContent).toContain('item · Any thing · optional, unlimited')
  })

  it('keeps a cleared Required count empty and saves it as 0', async () => {
    const field = open({ type: 'item', min: 2 })
    const required = control<HTMLInputElement>('Required count')
    expect(required.value).toBe('2')
    await enter(required, '')
    expect(required.value).toBe('')
    expect(field.value.min).toBeNull()
    expect(document.body.textContent).toContain('optional, unlimited')
    const payload = classPayload({ name: 'Board', description: '', fields: [field.value] })
    expect(payload.fields[0]).toMatchObject({ min: 0, max: null })
  })

  it('stores the accepted classes in the order picked, and none for any thing', async () => {
    const field = open({ type: 'item' })
    const accepts = control<HTMLInputElement>('Accepted classes')
    const press = async (key: string) => {
      accepts.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }))
      await flushPromises()
    }
    await enter(accepts, 'drive')
    await press('Enter')
    await enter(accepts, 'memory')
    await press('Enter')
    expect(field.value.accepts).toEqual(['cls-drive', 'cls-ram'])
    expect(document.body.textContent).toContain('item · Drive or Memory module')
    const payload = classPayload({ name: 'Server', description: '', fields: [field.value] })
    expect(payload.fields[0]).toMatchObject({ accepts_class_ids: ['cls-drive', 'cls-ram'] })

    // Backspace in the empty input takes the last chip off.
    await enter(accepts, '')
    await press('Backspace')
    await press('Backspace')
    expect(field.value.accepts).toEqual([])
    expect(document.body.textContent).toContain('item · Any thing')
  })
})
