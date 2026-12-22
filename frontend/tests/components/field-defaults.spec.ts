// Values a Thing gets without typing them, as the class editor sets them up:
// a field's default, Duplicate field (a copy that follows its source and may
// start with its values), a field's Copy or follow (in its ⋮), and how the
// history says why a value was written.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import ClassFieldRow from '../../src/components/ClassFieldRow.vue'
import ClassFieldsCard from '../../src/components/ClassFieldsCard.vue'
import { classPayload, duplicateField, emptyField, type FieldDraft } from '../../src/lib/classes'
import { describeEvent } from '../../src/lib/thingEvents'

let wrapper: ReturnType<typeof mount> | undefined
// A field's ⋮ (its list of actions has the same name).
const TRIGGER = 'button.ik-action-menu__trigger[aria-label="Field actions"]'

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
    const trigger = document.body.querySelectorAll(TRIGGER)[index]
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
    // Said in its row, set in the same Copy or follow as any field's.
    expect(document.body.textContent).toContain('Follows Box → Height')
    expect(document.body.textContent).toContain('Copies values from Box → Height on Save')
    expect(document.body.textContent).not.toContain('Copy values from Box → Height')
    await menu(1, 'Copy or follow…')
    const from = document.body.querySelector<HTMLSelectElement>(
      '[aria-label="Copy or follow from"]',
    )
    expect(from?.selectedOptions[0]?.text).toBe('Box → Height')
    const switches = [...document.body.querySelectorAll('.ik-toggle-field')]
      .filter((node) => node.closest('[role="dialog"], dialog'))
      .map((node) => [
        node.querySelector('.ik-toggle-field__label')?.textContent?.trim(),
        node.querySelector('input')?.checked,
      ])
    expect(switches).toEqual([
      ['Copy values now', true],
      ['Follow', true],
    ])
    await click(
      [...document.body.querySelectorAll('button')].find(
        (button) => button.textContent?.trim() === 'Done',
      ),
    )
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
    expect(document.body.textContent).not.toContain('Copies values from Box → Height')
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

// The source of a field's values was a Select under
// every saved field that had a partner of its type in the class, so it was
// hard to find, missing on a field just added, and limited to the class.
// It is the ⋮'s Copy or follow… now: a dialog for any value field, saved or
// new, with the fields of every class and the built-in ones.
describe('Copy or follow, in a field’s ⋮', () => {
  const box = {
    name: 'Box',
    fields: [
      { id: 'f-height', name: 'Height', type: 'number' as const, follows: null },
      {
        id: 'f-depth',
        name: 'Depth',
        type: 'number' as const,
        follows: { field_id: 'f-height', column: null, name: 'Box → Height' },
      },
      { id: 'f-label', name: 'Label', type: 'text' as const, follows: null },
    ],
  }
  function card(fields: FieldDraft[], props: Record<string, unknown> = {}) {
    const list = ref<FieldDraft[]>(fields)
    const host = defineComponent({
      render: () =>
        h(ClassFieldsCard, {
          fields: list.value,
          'onUpdate:fields': (value: FieldDraft[]) => (list.value = value),
          empty: 'No fields',
          errors: {},
          className: 'Gadget',
          others: [box],
          ...props,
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
    { ...emptyField('item'), id: 'f-lid', name: 'Lid' },
  ]
  const sent = (list: { value: FieldDraft[] }, index: number) =>
    classPayload({ name: 'Gadget', description: '', fields: list.value }).fields[index]

  async function openMenu(index: number) {
    const trigger = document.body.querySelectorAll(TRIGGER)[index]
    await click(trigger)
    const items = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    return [...(items?.querySelectorAll('[role="menuitem"]') ?? [])]
  }
  async function menuLabels(index: number) {
    const labels = (await openMenu(index)).map((item) => item.textContent?.trim())
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    return labels
  }
  async function openSource(index: number) {
    await click(
      (await openMenu(index)).find((item) => item.textContent?.trim() === 'Copy or follow…'),
    )
    return control<HTMLSelectElement>('Copy or follow from')
  }
  async function pick(select: HTMLSelectElement, text: string) {
    select.value = [...select.options].find((option) => option.text === text)?.value ?? ''
    select.dispatchEvent(new Event('change'))
    await flushPromises()
  }
  function toggle(label: string): HTMLInputElement {
    const root = [...document.body.querySelectorAll('.ik-toggle-field')].find(
      (node) => node.querySelector('.ik-toggle-field__label')?.textContent?.trim() === label,
    )
    const input = root?.querySelector<HTMLInputElement>('input')
    if (!input) throw new Error(`no ${label} switch`)
    return input
  }
  const button = (text: string) =>
    [...document.body.querySelectorAll('button')].find((node) => node.textContent?.trim() === text)

  it('is in the ⋮ of every value field, saved or new, not a viewer’s, and no row has a Select for it', async () => {
    card(saved())
    for (const index of [0, 1, 2, 3]) expect(await menuLabels(index)).toContain('Copy or follow…')
    // A slot holds Things, not values.
    expect(await menuLabels(4)).not.toContain('Copy or follow…')
    expect(document.body.textContent).not.toContain('Copy values from')
    expect(document.body.querySelector('[aria-label$="copy values from"]')).toBeNull()

    // A viewer has no ⋮, and sees no way to set it.
    wrapper?.unmount()
    card(saved(), { readonly: true })
    expect(document.body.querySelector(TRIGGER)).toBeNull()
    expect(document.body.textContent).not.toContain('Copy or follow')
  })

  it('offers the fields of its type of this class, of the others, and the built-in ones, by class', async () => {
    card(saved())
    const from = await openSource(1)
    // Saved ones of this class (not itself, not a new one), every other
    // class's, the built-in number fields; under their class's heading.
    expect(
      [...from.querySelectorAll<HTMLOptionElement>('optgroup option')].map((option) => option.text),
    ).toEqual([
      'Gadget → Price',
      'Box → Height',
      'Box → Depth',
      'Details → Quantity',
      'Purchase & warranty → Price',
    ])
    expect([...from.querySelectorAll('optgroup')].map((group) => group.label)).toEqual([
      'Gadget',
      'Box',
      'Details',
      'Purchase & warranty',
    ])
  })

  it('copies and follows a saved field’s source, by field', async () => {
    const list = card(saved())
    await pick(await openSource(1), 'Box → Height')
    // Another class's: only the Things that have it get a value.
    expect(document.body.textContent).toContain('have Box get the value they have there')
    await click(toggle('Copy values now'))
    await click(toggle('Follow'))
    await click(button('Done'))
    expect(sent(list, 1)).toMatchObject({
      id: 'f-current',
      copy_values_from: { field_id: 'f-height', column: null },
      follows: { field_id: 'f-height', column: null },
    })
    // The row says what it does, without a Select.
    expect(document.body.textContent).toContain(
      'Copies values from Box → Height on Save, where a thing leaves this field empty.',
    )
    expect(document.body.textContent).toContain('Follows Box → Height')

    // Opened again, it shows what is set; Follow alone off keeps the copy.
    expect((await openSource(1)).selectedOptions[0]?.text).toBe('Box → Height')
    expect([toggle('Copy values now').checked, toggle('Follow').checked]).toEqual([true, true])
    await click(toggle('Follow'))
    await click(button('Done'))
    expect(sent(list, 1)).toMatchObject({
      follows: null,
      copy_values_from: { field_id: 'f-height', column: null },
    })
  })

  // With the other classes' (or the built-in classes') list
  // not loaded, a field's saved source was in no choice: the dialog opened
  // with nothing picked, and Done sent no source, dropping it on Save.
  it('keeps a source it does not list, as set, when Done is pressed', async () => {
    const fields = saved()
    fields[1] = {
      ...fields[1]!,
      follows: { field_id: 'f-height', column: null, name: 'Box → Height' },
    }
    fields[0] = {
      ...fields[0]!,
      copyFrom: { field_id: 'f-firmware', column: null, name: 'Details → Firmware' },
      copyValues: true,
    }
    // Neither Box nor the built-in classes came: no choice names them.
    const list = card(fields, { others: [], blocks: [] })

    const from = await openSource(1)
    expect(from.selectedOptions[0]?.text).toBe('Box → Height')
    expect(toggle('Follow').checked).toBe(true)
    await click(button('Done'))
    expect(sent(list, 1)).toMatchObject({ follows: { field_id: 'f-height', column: null } })

    expect((await openSource(0)).selectedOptions[0]?.text).toBe('Details → Firmware')
    expect(toggle('Copy values now').checked).toBe(true)
    // Of another class (here a built-in one): only its Things get a value.
    expect(document.body.textContent).toContain('have Details get the value they have there')
    await click(button('Done'))
    expect(sent(list, 0)).toMatchObject({
      copy_values_from: { field_id: 'f-firmware', column: null },
    })
  })

  it('lets a field just added follow a built-in field, sent without an id', async () => {
    const list = card(saved())
    await pick(await openSource(3), 'Purchase & warranty → Price')
    expect(document.body.textContent).toContain(
      'Once, on Save: things that leave this field empty get the value they have there',
    )
    await click(toggle('Follow'))
    await click(button('Done'))
    const added = sent(list, 3)
    expect(added).not.toHaveProperty('id')
    expect(added).toMatchObject({
      name: 'Not saved yet',
      follows: { field_id: null, column: 'price' },
    })
    expect(added).not.toHaveProperty('copy_values_from')
    expect(document.body.textContent).toContain('Follows Purchase & warranty → Price')
  })

  it('copies but does not follow a field that follows another', async () => {
    const list = card(saved())
    await pick(await openSource(1), 'Box → Depth')
    expect(toggle('Follow').disabled).toBe(true)
    expect(document.body.textContent).toContain('Box → Depth follows another field')
    await click(toggle('Copy values now'))
    await click(button('Done'))
    expect(sent(list, 1)).toMatchObject({
      follows: null,
      copy_values_from: { field_id: 'f-depth', column: null },
    })
  })

  it('follows nothing for a field others follow, here or in another class', async () => {
    const fields = saved()
    fields[0] = {
      ...fields[0]!,
      follows: { field_id: 'f-current', column: null, name: 'Gadget → Current price' },
    }
    card(fields)
    await pick(await openSource(1), 'Box → Height')
    expect(toggle('Follow').disabled).toBe(true)
    expect(document.body.textContent).toContain('Other fields follow this one')
    wrapper?.unmount()
    document.body.innerHTML = ''

    // Box → Depth follows Box → Height: as a field of Box's own editor,
    // Height follows nothing.
    const list = ref<FieldDraft[]>([
      { ...emptyField('number'), id: 'f-height', name: 'Height' },
      { ...emptyField('number'), id: 'f-width', name: 'Width' },
    ])
    wrapper = mount(
      defineComponent({
        render: () =>
          h(ClassFieldsCard, {
            fields: list.value,
            'onUpdate:fields': (value: FieldDraft[]) => (list.value = value),
            empty: 'No fields',
            errors: {},
            className: 'Box',
            others: [{ name: 'Crate', fields: [{ ...box.fields[1]!, id: 'f-crate-depth' }] }],
          }),
      }),
      { attachTo: document.body },
    )
    await pick(await openSource(0), 'Box → Width')
    expect(toggle('Follow').disabled).toBe(true)
  })

  // A built-in class's custom field that follows this one counts as much as
  // another class's: the server refuses a chain through it.
  it('follows nothing for a field a built-in class’s custom field follows', async () => {
    card(saved(), {
      blocks: [
        {
          key: 'details',
          fields: [
            {
              id: 'f-firmware',
              name: 'Firmware',
              type: 'number',
              follows: { field_id: 'f-current', column: null, name: 'Gadget → Current price' },
            },
          ],
        },
      ],
    })
    const from = await openSource(1)
    // Listed under Details, beside its own number field; it follows another, so no Follow from it.
    expect(
      [...from.querySelectorAll('optgroup')]
        .find((group) => group.label === 'Details')
        ?.textContent?.includes('Details → Firmware'),
    ).toBe(true)
    await pick(from, 'Gadget → Price')
    expect(toggle('Follow').disabled).toBe(true)
    expect(document.body.textContent).toContain('Other fields follow this one')
  })

  it('drops the source when the field takes another type', async () => {
    const list = card(saved())
    await pick(await openSource(3), 'Gadget → Price')
    await click(toggle('Copy values now'))
    await click(toggle('Follow'))
    await click(button('Done'))
    expect(sent(list, 3)).toMatchObject({ follows: { field_id: 'f-price', column: null } })

    const type = control<HTMLSelectElement>('Field 4 type')
    type.value = [...type.options].find((option) => option.text === 'Text')?.value ?? ''
    type.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(sent(list, 3)).toMatchObject({ type: 'text', follows: null })
    expect(sent(list, 3)).not.toHaveProperty('copy_values_from')
    expect(document.body.textContent).not.toContain('Gadget → Price')
    // Its new type's fields are what it is offered now.
    const from = await openSource(3)
    expect(
      [...from.querySelectorAll<HTMLOptionElement>('optgroup option')].map((option) => option.text),
    ).toEqual([
      'Gadget → Shop',
      'Box → Label',
      'Details → Manufacturer',
      'Details → Model',
      'Details → Serial number',
      'Purchase & warranty → Shop',
    ])
  })

  it('clears what a row copies with Stop copying, and both with the dialog’s Clear', async () => {
    const list = card(saved())
    await pick(await openSource(1), 'Gadget → Price')
    await click(toggle('Copy values now'))
    await click(toggle('Follow'))
    await click(button('Done'))
    await click(button('Stop copying'))
    expect(sent(list, 1)).not.toHaveProperty('copy_values_from')
    expect(sent(list, 1)).toMatchObject({ follows: { field_id: 'f-price', column: null } })
    expect(document.body.textContent).not.toContain('Copies values from')

    await openSource(1)
    await click(button('Clear'))
    expect(sent(list, 1)).toMatchObject({ follows: null })
    expect(sent(list, 1)).not.toHaveProperty('copy_values_from')
    expect(document.body.textContent).not.toContain('Follows Gadget → Price')
  })
})

describe('the history', () => {
  const change = { class: { id: 'c-box', name: 'Box' }, field: 'Height', from: null, to: '10' }

  it('says why a value was written without being typed', () => {
    for (const [reason, why] of [
      ['class_applied', 'defaults of the class'],
      ['builtin_added', 'defaults of the block'],
      ['default', 'the field’s default'],
      // Copy or follow copies from any field, not only a duplicate's original.
      ['copied', 'copied from another field'],
      ['caught_up', 'it was behind what it follows'],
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
