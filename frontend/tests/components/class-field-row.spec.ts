// One field of a class in its editor, on the kit's v2 controls: the type
// picker resets what the other type kept, a cleared Required count stays
// empty in the field and saves as 0, Accepts stores the class id, and an
// item slot's Required switch says what its count asks and sets it.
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
    await choose(control<HTMLSelectElement>('Field 1 type'), 'Item slot')
    expect(field.value.type).toBe('item')
    expect(field.value.unit).toBe('')
    expect(field.value.required).toBe(false)
    expect(control<HTMLInputElement>('Required count').value).toBe('0')
  })

  it('keeps a cleared Required count empty and saves it as 0', async () => {
    const field = open({ type: 'item', min: 2 })
    const required = control<HTMLInputElement>('Required count')
    expect(required.value).toBe('2')
    await enter(required, '')
    expect(required.value).toBe('')
    expect(field.value.min).toBeNull()
    const payload = classPayload({ name: 'Board', description: '', fields: [field.value] })
    expect(payload.fields[0]).toMatchObject({ min: 0, max: null })
  })

  // Misaka, 2026-11-29: the slot's switch stood shut beside "Required 2",
  // "Slots are optional" under it. It is the count's now, both ways.
  it("an item slot's Required switch is on while its count asks for any, and sets it", async () => {
    const field = open({ type: 'item', min: 2 })
    const toggle = () =>
      document.body.querySelector<HTMLInputElement>('.c-field__slot [role="switch"]')!
    const words = () => toggle().closest('.ik-toggle-field')?.textContent ?? ''
    const count = () => control<HTMLInputElement>('Required count')
    expect(toggle().disabled).toBe(false)
    expect(toggle().getAttribute('aria-checked')).toBe('true')
    expect(words()).toContain('Needs 2 or more')

    // The count down to none turns it off; cleared, the same.
    await enter(count(), '0')
    expect(toggle().getAttribute('aria-checked')).toBe('false')
    expect(words()).toContain('May stay empty')
    await enter(count(), '')
    expect(toggle().getAttribute('aria-checked')).toBe('false')

    // Switched on: at least one. Off: none.
    toggle().click()
    await flushPromises()
    expect(field.value.min).toBe(1)
    expect(count().value).toBe('1')
    expect(words()).toContain('Needs 1 or more')
    toggle().click()
    await flushPromises()
    expect(field.value.min).toBe(0)
    expect(count().value).toBe('0')

    // A count typed above none turns it on again.
    await enter(count(), '3')
    expect(toggle().getAttribute('aria-checked')).toBe('true')
    expect(words()).toContain('Needs 3 or more')
  })

  // Rei, #467 r1: with Max at the count, "Needs 2 or more" stood beside
  // "Max 2". The switch says the Max too, as the save keeps it.
  it("an item slot's Required switch says its Max as well", async () => {
    open({ type: 'item', min: 2, max: 2 })
    const words = () =>
      document.body.querySelector('.c-field__slot [role="switch"]')?.closest('.ik-toggle-field')
        ?.textContent ?? ''
    const max = () => control<HTMLInputElement>('Maximum count')
    expect(words()).toContain('Needs exactly 2')
    expect(words()).not.toContain('or more')

    await enter(max(), '5')
    expect(words()).toContain('Needs 2 to 5')

    // No limit: or more.
    await enter(max(), '')
    expect(words()).toContain('Needs 2 or more')

    // Required raised past a Max of 3: the save keeps Max at Required.
    await enter(max(), '3')
    await enter(control<HTMLInputElement>('Required count'), '4')
    expect(words()).toContain('Needs exactly 4')
  })

  // Rei, #467: the caption and the save each worked out the Max the save
  // keeps; they must say the same, or the switch promises a Max not saved.
  it("an item slot's caption says the Max its save sends", async () => {
    const field = open({ type: 'item', min: 2, max: 3 })
    await enter(control<HTMLInputElement>('Required count'), '4')
    const words =
      document.body.querySelector('.c-field__slot [role="switch"]')?.closest('.ik-toggle-field')
        ?.textContent ?? ''
    expect(words).toContain('Needs exactly 4')
    expect(
      classPayload({ name: 'Server', description: '', fields: [field.value] }).fields[0],
    ).toMatchObject({ min: 4, max: 4 })
    // No Max: no limit, in both.
    await enter(control<HTMLInputElement>('Maximum count'), '')
    expect(
      document.body.querySelector('.c-field__slot .ik-toggle-field')?.textContent ?? '',
    ).toContain('Needs 4 or more')
    expect(
      classPayload({ name: 'Server', description: '', fields: [field.value] }).fields[0],
    ).toMatchObject({ min: 4, max: null })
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
    const payload = classPayload({ name: 'Server', description: '', fields: [field.value] })
    expect(payload.fields[0]).toMatchObject({ accepts_class_ids: ['cls-drive', 'cls-ram'] })

    // Backspace in the empty input takes the last chip off.
    await enter(accepts, '')
    await press('Backspace')
    await press('Backspace')
    expect(field.value.accepts).toEqual([])
  })
})
