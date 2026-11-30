// Date, Choice and Yes/No class fields: the class editor sets a choice's
// options (added, moved, removed, renamed with its things) and a default
// picked for its type; a field in use offers every type but a slot (the
// server reads its values anew); the Thing form fills each with its own control, a yes/no left
// unanswered apart from No; pages, tables, cards and History show a date in
// the account's format and a yes/no as Yes or No.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import ClassFieldInput from '../../src/components/ClassFieldInput.vue'
import ClassFieldRow from '../../src/components/ClassFieldRow.vue'
import ClassFieldsCard from '../../src/components/ClassFieldsCard.vue'
import FieldSourceModal from '../../src/components/FieldSourceModal.vue'
import {
  classPayload,
  emptyField,
  type FieldDraft,
  fieldDrafts,
  fieldErrors,
  valueText,
} from '../../src/lib/classes'
import { historyRows } from '../../src/lib/history'
import { describeEvent, fieldEditLines } from '../../src/lib/thingEvents'
import { suggestions } from '../../src/lib/thingQuery'
import { type BlockField, refusedField } from '../../src/lib/thingFormBlocks'
import { cellText, classFieldColumns, sortLine } from '../../src/lib/thingTable'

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

async function choose(select: HTMLSelectElement, label: string) {
  const row = [...select.options].find((option) => option.text === label)
  if (!row) throw new Error(`no ${label} choice`)
  select.value = row.value
  select.dispatchEvent(new Event('change'))
  await flushPromises()
}

async function press(label: string) {
  const button = [...document.body.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.getAttribute('aria-label') === label || one.textContent?.trim() === label,
  )
  if (!button) throw new Error(`no ${label} button`)
  button.click()
  await flushPromises()
}

const choicesOf = (select: HTMLSelectElement) => [...select.options].map((option) => option.text)

function openRow(start: Partial<FieldDraft> = {}) {
  const field = ref<FieldDraft>({ ...emptyField(), name: 'Mount', ...start })
  const host = defineComponent({
    render: () =>
      h(ClassFieldRow, {
        field: field.value,
        'onUpdate:field': (value: FieldDraft) => (field.value = value),
        index: 0,
        count: 1,
      }),
  })
  wrapper = mount(host, { attachTo: document.body })
  return field
}

const saved = (field: FieldDraft) =>
  classPayload({ name: 'Lens', description: '', fields: [field] }).fields[0]

describe('a Choice field in the class editor', () => {
  it('lists its options in order: added, moved up, removed, and saved so', async () => {
    const field = openRow()
    expect(choicesOf(control('Field 1 type'))).toEqual([
      'Text',
      'Number',
      'Link',
      'Date',
      'Choice',
      'Yes/No',
      'Item slot',
    ])
    await choose(control('Field 1 type'), 'Choice')
    await enter(control('Mount option 1'), 'EF')
    await press('Add option')
    await enter(control('Mount option 2'), 'RF')
    await press('Add option')
    await enter(control('Mount option 3'), 'M42')
    await press('Move RF up')
    await press('Remove M42')
    expect(saved(field.value)).toMatchObject({ type: 'choice', options: ['RF', 'EF'] })
    // The default is one of them, picked.
    expect(choicesOf(control('Mount default'))).toEqual(['None', 'RF', 'EF'])
    await choose(control('Mount default'), 'EF')
    expect(saved(field.value)).toMatchObject({ default: 'EF' })
    // An option removed takes the default with it.
    await press('Remove EF')
    expect(saved(field.value)).toMatchObject({ options: ['RF'], default: null })
  })

  it('sends a saved option renamed as a rename, and its default follows the new name', async () => {
    const [stored] = fieldDrafts([
      {
        id: 'f-mount',
        name: 'Mount',
        type: 'choice',
        unit: null,
        required: false,
        min: 0,
        max: null,
        accepts_classes: [],
        options: ['EF', 'RF'],
        default: 'RF',
        follows: null,
        values_count: 3,
        slotted_count: 0,
      },
    ])
    const field = openRow(stored)
    await enter(control('Mount option 2'), 'RF mount')
    expect(saved(field.value)).toMatchObject({
      options: ['EF', 'RF mount'],
      option_renames: { RF: 'RF mount' },
      default: 'RF mount',
    })
  })

  it('cannot save without an option, nor with one twice', () => {
    const empty = { ...emptyField('choice'), name: 'Mount' }
    expect(fieldErrors([empty])[empty.key]).toBe('Add at least one option')
    const twice = {
      ...empty,
      options: [
        { key: 'a', text: 'EF', was: null },
        { key: 'b', text: 'ef', was: null },
      ],
    }
    expect(fieldErrors([twice])[twice.key]).toBe('ef is in the list twice')
  })
})

describe('a Date and a Yes/No default', () => {
  it('a date default is picked from a calendar, a yes/no one from Yes or No', async () => {
    const field = openRow({ name: 'Sealed' })
    await choose(control('Field 1 type'), 'Yes/No')
    expect(choicesOf(control('Sealed default'))).toEqual(['None', 'Yes', 'No'])
    await choose(control('Sealed default'), 'No')
    expect(saved(field.value)).toMatchObject({ type: 'boolean', default: 'false' })
    // A default of one type is no value of another: it goes with the change.
    await choose(control('Field 1 type'), 'Date')
    expect(saved(field.value)).toMatchObject({ type: 'date', default: null })
    expect(document.body.querySelector('input[type="date"]')).not.toBeNull()
  })
})

describe('the type of a field in use', () => {
  function card(type: 'text' | 'number' | 'date') {
    const fields = ref(
      fieldDrafts([
        {
          id: 'f-1',
          name: 'Serviced',
          type,
          unit: null,
          required: false,
          min: 0,
          max: null,
          accepts_classes: [],
          options: [],
          default: null,
          follows: null,
          values_count: 4,
          slotted_count: 0,
        },
      ]),
    )
    const stored = fields.value.map((field) => ({
      id: field.id as string,
      name: field.name,
      type,
      unit: null,
      required: false,
      min: 0,
      max: null,
      accepts_classes: [],
      options: [],
      default: null,
      follows: null,
      values_count: 4,
      slotted_count: 0,
    }))
    wrapper = mount(
      () =>
        h(ClassFieldsCard, {
          fields: fields.value,
          'onUpdate:fields': (value: FieldDraft[]) => (fields.value = value),
          empty: 'No fields',
          errors: {},
          stored,
        }),
      { attachTo: document.body },
    )
  }

  it('changes from text to any type with a value, never to a slot', () => {
    card('text')
    expect(choicesOf(control('Field 1 type'))).toEqual([
      'Text',
      'Number',
      'Link',
      'Date',
      'Choice',
      'Yes/No',
    ])
  })

  it('changes from a date to any type with a value, never to a slot', () => {
    card('date')
    expect(choicesOf(control('Field 1 type'))).toEqual([
      'Text',
      'Number',
      'Link',
      'Date',
      'Choice',
      'Yes/No',
    ])
  })
})

describe('the Thing form', () => {
  function input(field: Partial<BlockField>, start = '') {
    const value = ref<string | undefined>(start)
    wrapper = mount(
      () =>
        h(ClassFieldInput, {
          field: { id: 'f-1', name: 'Sealed', type: 'boolean', required: false, ...field },
          modelValue: value.value,
          'onUpdate:modelValue': (next: string | undefined) => (value.value = next),
        }),
      { attachTo: document.body },
    )
    return value
  }
  const segments = () =>
    [...document.body.querySelectorAll('[role="radio"]')].map((one) => one.textContent?.trim())
  const segment = async (label: string) => {
    const found = [...document.body.querySelectorAll<HTMLElement>('[role="radio"]')].find(
      (one) => one.textContent?.trim() === label,
    )
    found?.click()
    await flushPromises()
  }

  it('keeps an optional yes/no unanswered apart from No', async () => {
    const value = input({})
    expect(segments()).toEqual(['Not set', 'Yes', 'No'])
    await segment('No')
    expect(value.value).toBe('false')
    await segment('Not set')
    expect(value.value).toBe('')
  })

  it('offers a required yes/no as Yes or No', async () => {
    const value = input({ required: true })
    expect(segments()).toEqual(['Yes', 'No'])
    await segment('Yes')
    expect(value.value).toBe('true')
  })

  it('picks a choice from its options, in their order, or none', async () => {
    const value = input({ name: 'Mount', type: 'choice', options: ['RF', 'EF'] }, 'EF')
    const select = document.body.querySelector('select') as HTMLSelectElement
    expect(choicesOf(select)).toEqual(['Pick one', 'RF', 'EF'])
    await choose(select, 'RF')
    expect(value.value).toBe('RF')
    await choose(select, 'Pick one')
    expect(value.value).toBe('')
  })

  it('picks a date', () => {
    input({ name: 'Serviced', type: 'date' }, '2026-11-29')
    expect(document.body.querySelector('input[type="date"]')).not.toBeNull()
  })

  it('says beside the field what a value the server refused should be', () => {
    const fields: BlockField[] = [
      { id: 'f-d', name: 'Serviced', type: 'date', required: false },
      { id: 'f-c', name: 'Mount', type: 'choice', required: false, options: ['EF', 'RF'] },
    ]
    const refused = (id: string) =>
      refusedField(fields, { code: 'thing.invalid_field_value', params: { field_id: id } })
    expect(refused('f-d')).toEqual({ id: 'f-d', message: 'Serviced must be a date' })
    expect(refused('f-c')).toEqual({ id: 'f-c', message: 'Mount must be one of EF or RF' })
  })
})

describe('the values as pages, tables, cards and History show them', () => {
  it('a date in the account format, a yes/no as Yes or No, a choice as it is', () => {
    expect(valueText({ type: 'date', value: '2026-11-29', unit: null })).toBe('29 Nov 2026')
    expect(valueText({ type: 'boolean', value: 'true', unit: null })).toBe('Yes')
    expect(valueText({ type: 'boolean', value: 'false', unit: null })).toBe('No')
    expect(valueText({ type: 'choice', value: 'RF', unit: null })).toBe('RF')
  })

  it('a table cell and a card line read the same', () => {
    const fields = classFieldColumns([
      {
        id: 'c-lens',
        name: 'Lens',
        description: null,
        things_count: 1,
        created_at: '',
        updated_at: '',
        fields: [
          { id: 'f-s', name: 'Serviced', type: 'date', unit: null, options: [] },
          { id: 'f-b', name: 'Sealed', type: 'boolean', unit: null, options: [] },
        ],
      },
    ] as never)
    const thing = { fields: { 'lens.serviced': '2026-11-29', 'lens.sealed': 'false' } } as never
    expect(cellText(thing, 'lens.serviced', fields)).toBe('29 Nov 2026')
    expect(cellText(thing, 'lens.sealed', fields)).toBe('No')
    expect(
      sortLine({ ...(thing as object), hidden_fields: [] } as never, 'lens.sealed', fields),
    ).toBe('Sealed · No')
  })

  it('History says a yes/no changed from No to Yes', () => {
    const lines = fieldEditLines({
      event_type: 'fields_changed',
      payload: { changes: [{ field: 'Sealed', type: 'boolean', from: 'false', to: 'true' }] },
    })
    expect(lines?.[0]).toMatchObject({ title: 'Changed Sealed', meta: 'No → Yes' })
  })

  it('History says why a class save changed a value: its type, or an option renamed', () => {
    const retyped = describeEvent({
      event_type: 'fields_changed',
      payload: {
        reason: 'type_changed',
        changes: [{ field: 'Sealed', from_type: 'boolean', type: 'text', from: 'true', to: 'Yes' }],
      },
    })
    expect(retyped).toMatchObject({
      title: 'Changed Sealed',
      meta: 'Yes → Yes · the field’s type changed',
    })
    const renamed = describeEvent({
      event_type: 'fields_changed',
      payload: {
        reason: 'option_renamed',
        changes: [{ field: 'Mount', type: 'choice', from: 'EF', to: 'Canon EF' }],
      },
    })
    expect(renamed).toMatchObject({ meta: 'EF → Canon EF · an option was renamed' })
  })
})

describe('the search', () => {
  const vocabulary = {
    classes: [
      {
        name: 'Lens',
        fields: [
          { name: 'Mount', type: 'choice', options: ['Canon EF', 'RF'] },
          { name: 'Sealed', type: 'boolean' },
        ],
      },
    ],
    tags: [],
    places: [],
  }
  const offered = (text: string) =>
    suggestions(text, text.length, vocabulary).map((one) => one.text.trim())

  it("offers a choice field's options and a yes/no's answers after field:", () => {
    // Then, as after any key, no filter on it.
    expect(offered('lens.mount:')).toEqual([
      'lens.mount:"Canon EF"',
      'lens.mount:RF',
      'lens.mount:any',
    ])
    expect(offered('lens.sealed:')).toEqual([
      'lens.sealed:yes',
      'lens.sealed:no',
      'lens.sealed:any',
    ])
  })
})

describe('a class save that changed values, in History', () => {
  it('says why beside what changed: the type, or an option renamed', () => {
    const entry = (
      id: string,
      payload: Record<string, unknown>,
      save_id: string | null = null,
    ) => ({
      id: `019f0000-0000-7000-8000-00000000000${id}`,
      thing_id: '019f0000-0000-7000-8000-0000000000b1',
      event_type: 'fields_changed',
      payload,
      save_id,
      created_at: `2026-11-29T10:0${id}:00Z`,
      created_by_id: null,
    })
    const { rows } = historyRows(
      [
        entry('2', {
          reason: 'option_renamed',
          changes: [{ field: 'Mount', type: 'choice', from: 'EF', to: 'Canon EF' }],
        }),
        entry('1', {
          reason: 'type_changed',
          changes: [
            { field: 'Sealed', from_type: 'boolean', type: 'text', from: 'false', to: 'No' },
          ],
        }),
      ],
      true,
    )
    expect(rows.map((row) => row.meta)).toEqual([
      'EF → Canon EF · an option was renamed',
      'No → No · the field’s type changed',
    ])

    // Two fields' options renamed in one save: the reason once.
    const save = '019f0000-0000-7000-8000-00000000aaaa'
    const renamed = (id: string, field: string) =>
      entry(
        id,
        { reason: 'option_renamed', changes: [{ field, type: 'choice', from: 'A', to: 'B' }] },
        save,
      )
    const [row] = historyRows([renamed('4', 'Mount'), renamed('3', 'Hood')], true).rows
    expect(row?.meta).toBe('Hood, Mount · an option was renamed')
  })
})

describe('a choice field’s Copy or follow', () => {
  it('copies another choice’s values but cannot follow it', async () => {
    const body = { field_id: 'f-body-mount', column: null, name: 'Body → Mount' }
    wrapper = mount(FieldSourceModal, {
      attachTo: document.body,
      props: {
        show: true,
        field: { ...emptyField('choice'), name: 'Mount', copyFrom: body, copyValues: true },
        choices: [
          {
            value: 'field:f-body-mount',
            source: body,
            group: 'Body',
            otherClass: true,
            followable: true,
          },
        ],
        followed: false,
      },
    })
    await flushPromises()
    const toggles = [
      ...document.body.querySelectorAll<HTMLInputElement>('dialog[open] input'),
    ].filter((input) => input.type === 'checkbox')
    expect(toggles.map((input) => input.disabled)).toEqual([false, true])
    expect(document.body.textContent).toContain('A choice field copies values but follows none')
  })
})
