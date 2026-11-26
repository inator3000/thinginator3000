// Values a Thing gets without typing them, as the class editor sets them up:
// a field's default, Duplicate field (a copy that follows its source and may
// start with its values), and how the history says why a value was written.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import ClassFieldRow from '../../src/components/ClassFieldRow.vue'
import ClassFieldsCard from '../../src/components/ClassFieldsCard.vue'
import { classPayload, duplicateField, emptyField, type FieldDraft } from '../../src/lib/classes'
import { describeEvent } from '../../src/lib/thingEvents'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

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

async function click(node: Element | null | undefined) {
  if (!node) throw new Error('nothing to click')
  ;(node as HTMLElement).click()
  await flushPromises()
}

function row(start: Partial<FieldDraft>, props: Record<string, unknown> = {}) {
  const field = ref<FieldDraft>({ ...emptyField(), name: 'Height', ...start })
  const host = defineComponent({
    render: () =>
      h(ClassFieldRow, {
        field: field.value,
        'onUpdate:field': (value: FieldDraft) => (field.value = value),
        index: 0,
        count: 1,
        ...props,
      }),
  })
  wrapper = mount(host, { attachTo: document.body })
  return field
}

describe('a field’s default', () => {
  it('is typed beside the field and saved with it; a slot has none', async () => {
    const field = row({ type: 'number', unit: 'cm' })
    await enter(control<HTMLInputElement>('Height default'), ' 2.5 ')
    expect(document.body.textContent).toContain('2.5 by default')
    expect(
      classPayload({ name: 'Box', description: '', fields: [field.value] }).fields[0],
    ).toMatchObject({ default: '2.5', follows: null })

    const type = control<HTMLSelectElement>('Field 1 type')
    const slot = [...type.options].find((option) => option.text === 'Item slot')
    type.value = slot?.value ?? ''
    type.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(field.value.default).toBe('')
    expect(document.body.querySelector('[aria-label="Height default"]')).toBeNull()
  })

  it('offers to fill the things left empty once a saved field of a class in use gets a new one', async () => {
    const field = row(
      { id: 'f-height', type: 'number', default: '' },
      { inUse: true, storedDefault: null },
    )
    expect(document.body.textContent).not.toContain('Fill empty things too')
    await enter(control<HTMLInputElement>('Height default'), '10')
    expect(document.body.textContent).toContain('Fill empty things too')
    const toggle = [
      ...document.body.querySelectorAll<HTMLInputElement>('input[type="checkbox"]'),
    ].find((input) =>
      input.closest('label, .ik-toggle-field')?.textContent?.includes('Fill empty things too'),
    )
    await click(toggle)
    expect(
      classPayload({ name: 'Box', description: '', fields: [field.value] }).fields[0],
    ).toMatchObject({ id: 'f-height', default: '10', fill_empty: true })
  })

  it('says what a field follows, and Stop following lets it live on its own', async () => {
    const field = row({
      id: 'f-outside',
      type: 'number',
      follows: { field_id: 'f-height', column: null, name: 'Box → Height' },
    })
    expect(document.body.textContent).toContain('Follows Box → Height')
    await click(
      [...document.body.querySelectorAll('button')].find(
        (button) => button.textContent?.trim() === 'Stop following',
      ),
    )
    expect(field.value.follows).toBeNull()
    expect(document.body.textContent).not.toContain('Follows Box → Height')
    expect(
      classPayload({ name: 'Box', description: '', fields: [field.value] }).fields[0],
    ).toMatchObject({ follows: null })
  })
})

describe('Duplicate field', () => {
  function card(fields: FieldDraft[]) {
    const list = ref<FieldDraft[]>(fields)
    const host = defineComponent({
      render: () =>
        h(ClassFieldsCard, {
          fields: list.value,
          'onUpdate:fields': (value: FieldDraft[]) => (list.value = value),
          empty: 'No fields',
          errors: {},
          className: 'Box',
        }),
    })
    wrapper = mount(host, { attachTo: document.body })
    return list
  }

  async function menu(index: number, label: string) {
    const trigger = document.body.querySelectorAll('[aria-label="Field actions"]')[index]
    await click(trigger)
    const items = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    await click(
      [...(items?.querySelectorAll('[role="menuitem"]') ?? [])].find(
        (option) => option.textContent?.trim() === label,
      ),
    )
  }
  const duplicate = (index: number) => menu(index, 'Duplicate field')

  it('puts a copy under a saved field that follows it and starts with its values', async () => {
    const list = card([
      { ...emptyField('number'), id: 'f-height', name: 'Height', unit: 'cm', default: '10' },
      { ...emptyField('text'), id: 'f-colour', name: 'Colour' },
    ])
    await duplicate(0)
    expect(list.value.map((field) => field.name)).toEqual(['Height', 'Height (copy)', 'Colour'])
    const copy = list.value[1] as FieldDraft
    expect(copy).toMatchObject({
      id: null,
      type: 'number',
      unit: 'cm',
      default: '10',
      copyValues: true,
    })
    expect(document.body.textContent).toContain('Follows Box → Height')
    expect(document.body.textContent).toContain('Copy values from Box → Height')
    expect(classPayload({ name: 'Box', description: '', fields: list.value }).fields[1]).toEqual({
      name: 'Height (copy)',
      type: 'number',
      required: false,
      unit: 'cm',
      default: '10',
      follows: { field_id: 'f-height', column: null },
      copy_values_from: { field_id: 'f-height', column: null },
    })

    // Another copy is named apart.
    await duplicate(0)
    expect(list.value[1]?.name).toBe('Height (copy 2)')

    // The original deleted: its copies follow nothing and start empty.
    await menu(0, 'Delete field')
    expect(
      list.value.map((field) => [field.name, field.follows, field.copyFrom, field.copyValues]),
    ).toEqual([
      ['Height (copy 2)', null, null, false],
      ['Height (copy)', null, null, false],
      ['Colour', null, null, false],
    ])
    expect(document.body.textContent).not.toContain('Follows Box → Height')
    expect(document.body.textContent).not.toContain('Copy values from Box → Height')
  })

  it('copies a slot, or a field not saved yet, without a source', () => {
    const lid = duplicateField({ ...emptyField('item'), id: 'f-lid', name: 'Lid' }, 'Box', ['Lid'])
    const note = duplicateField({ ...emptyField('text'), name: 'Note' }, 'Box', ['Note'])
    const [lidOut, noteOut] = classPayload({
      name: 'Box',
      description: '',
      fields: [lid, note],
    }).fields
    expect(lidOut).toMatchObject({ name: 'Lid (copy)', type: 'item' })
    expect(lidOut).not.toHaveProperty('follows')
    expect(noteOut).toMatchObject({ name: 'Note (copy)', follows: null })
    expect(noteOut).not.toHaveProperty('copy_values_from')
  })
})

describe('Copy values from, on a saved field', () => {
  function card(fields: FieldDraft[]) {
    const list = ref<FieldDraft[]>(fields)
    const host = defineComponent({
      render: () =>
        h(ClassFieldsCard, {
          fields: list.value,
          'onUpdate:fields': (value: FieldDraft[]) => (list.value = value),
          empty: 'No fields',
          errors: {},
          className: 'Gadget',
        }),
    })
    wrapper = mount(host, { attachTo: document.body })
    return list
  }
  const saved = () => [
    { ...emptyField('number'), id: 'f-price', name: 'Price' },
    { ...emptyField('number'), id: 'f-current', name: 'Current price' },
    { ...emptyField('text'), id: 'f-shop', name: 'Shop' },
    { ...emptyField('number'), name: 'Not saved yet' },
  ]
  const sent = (list: { value: FieldDraft[] }) =>
    classPayload({ name: 'Gadget', description: '', fields: list.value }).fields[1]
  async function pick(select: HTMLSelectElement, text: string) {
    select.value = [...select.options].find((option) => option.text === text)?.value ?? ''
    select.dispatchEvent(new Event('change'))
    await flushPromises()
  }
  const followToggle = () =>
    [...document.body.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')].find((input) =>
      input.closest('label, .ik-toggle-field')?.textContent?.includes('Follow Price'),
    )

  it('offers the saved fields of its class and type, and copies once on Save', async () => {
    const list = card(saved())
    const from = control<HTMLSelectElement>('Current price copy values from')
    // Its own type and class, saved; not itself, not a text, not one not saved yet.
    expect(
      [...from.options].map((option) => option.text).filter((text) => text !== 'Nothing'),
    ).toEqual(['Price'])
    // A text field has no other text field to copy from; a new field copies only as a duplicate.
    expect(document.body.querySelector('[aria-label="Shop copy values from"]')).toBeNull()
    expect(document.body.querySelector('[aria-label="Not saved yet copy values from"]')).toBeNull()

    await pick(from, 'Price')
    expect(sent(list)).toMatchObject({
      id: 'f-current',
      follows: null,
      copy_values_from: { field_id: 'f-price', column: null },
    })

    // And follows it, if asked.
    await click(followToggle())
    expect(sent(list)).toMatchObject({
      follows: { field_id: 'f-price', column: null },
      copy_values_from: { field_id: 'f-price', column: null },
    })
    await click(followToggle())
    expect(sent(list)).toMatchObject({ follows: null })

    // Nothing picked: nothing copied.
    await pick(from, 'Nothing')
    expect(sent(list)).not.toHaveProperty('copy_values_from')
    expect(sent(list)).toMatchObject({ follows: null })
  })

  it('offers no following of a field that follows another, nor for one others follow', async () => {
    const fields = saved()
    fields[0] = {
      ...fields[0]!,
      follows: { field_id: null, column: 'price', name: 'Purchase → Price' },
    }
    card(fields)
    await pick(control<HTMLSelectElement>('Current price copy values from'), 'Price')
    expect(followToggle()).toBeUndefined()
  })
})

describe('the history', () => {
  const change = { class: { id: 'c-box', name: 'Box' }, field: 'Height', from: null, to: '10' }

  it('says why a value was written without being typed', () => {
    for (const [reason, why] of [
      ['class_applied', 'defaults of the class'],
      ['builtin_added', 'defaults of the block'],
      ['default', 'the field’s default'],
      ['copied', 'copied from the field it duplicates'],
    ]) {
      const view = describeEvent({
        event_type: 'fields_changed',
        payload: { changes: [change], reason },
      })
      expect(view.meta).toContain(why)
    }
    const typed = describeEvent({ event_type: 'fields_changed', payload: { changes: [change] } })
    expect(typed.meta).not.toContain('default')
  })
})
