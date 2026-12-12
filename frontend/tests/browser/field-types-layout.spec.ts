// How a Choice field's options sit in the class editor and how the Thing
// form's Date, Choice and Yes/No inputs sit, in Chromium with the kit's and
// the app's styles, at a desktop's width and a phone's (390px): nothing runs
// past the card, an option's box keeps room to read it, its buttons keep a
// finger's size, and Not set / Yes / No stay on one line.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { defineComponent, h, ref } from 'vue'
import ClassFieldInput from '../../src/components/ClassFieldInput.vue'
import ClassFieldsCard from '../../src/components/ClassFieldsCard.vue'
import { emptyField, emptyOption, type FieldDraft } from '../../src/lib/classes'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const box = (node: Element | null | undefined) => node?.getBoundingClientRect() ?? new DOMRect()

function within(inner: Element | null | undefined, outer: Element | null | undefined) {
  const a = box(inner)
  const b = box(outer)
  expect(a.width).toBeGreaterThan(0)
  expect(a.left).toBeGreaterThanOrEqual(b.left - 0.5)
  expect(a.right).toBeLessThanOrEqual(b.right + 0.5)
}

describe.each([
  ['a desktop', 1280, 850],
  ['a phone', 390, 390],
] as const)('on %s', (_name, viewport, width) => {
  it('a choice field lists its options inside its row, each readable, its buttons a finger wide', async () => {
    await page.viewport(viewport, 844)
    const fields = ref<FieldDraft[]>([
      {
        ...emptyField('choice'),
        name: 'Mount',
        options: ['Canon EF', 'Canon RF', 'Sony E (full frame and APS-C)'].map(emptyOption),
      },
    ])
    const Host = defineComponent({
      setup: () => () =>
        h('div', { style: `width: ${width}px; box-sizing: border-box; padding: 8px` }, [
          h(ClassFieldsCard, {
            fields: fields.value,
            'onUpdate:fields': (value: FieldDraft[]) => (fields.value = value),
            errors: {},
            empty: 'No fields',
          }),
        ]),
    })
    wrapper = mount(Host, { attachTo: document.body })
    await flushPromises()
    const row = document.querySelector('[data-field-row]')
    const options = [...document.querySelectorAll<HTMLElement>('.c-options__row')]
    expect(options).toHaveLength(3)
    for (const option of options) {
      within(option, row)
      const input = option.querySelector('input')
      expect(box(input).width).toBeGreaterThanOrEqual(width > 400 ? 300 : 160)
      for (const button of option.querySelectorAll('button')) {
        expect(box(button).width).toBeGreaterThanOrEqual(28)
        expect(box(button).height).toBeGreaterThanOrEqual(28)
        within(button, row)
      }
    }
    // Its default is picked from the options, in the row's value line.
    within(document.querySelector('[aria-label="Mount default"]'), row)
    within(document.querySelector('.c-options__add'), row)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(viewport)
  })

  it('the Thing form fills a date, a choice and a yes/no within its column', async () => {
    await page.viewport(viewport, 844)
    const values = ref<Record<string, string | undefined>>({ d: '', c: '', b: '' })
    const fields = [
      { id: 'd', name: 'Serviced', type: 'date', required: false },
      {
        id: 'c',
        name: 'Mount',
        type: 'choice',
        required: false,
        options: ['Canon EF', 'Sony E (full frame and APS-C)'],
      },
      { id: 'b', name: 'Weather sealed', type: 'boolean', required: false },
    ]
    const Host = defineComponent({
      setup: () => () =>
        h(
          'div',
          {
            class: 'column',
            style: `width: ${Math.min(width, 560)}px; box-sizing: border-box; padding: 16px; display: grid; gap: 12px`,
          },
          fields.map((field) =>
            h(ClassFieldInput, {
              field,
              modelValue: values.value[field.id],
              'onUpdate:modelValue': (next: string | undefined) => {
                values.value[field.id] = next
              },
            }),
          ),
        ),
    })
    wrapper = mount(Host, { attachTo: document.body })
    await flushPromises()
    const column = document.querySelector('.column')
    for (const id of ['d', 'c', 'b'])
      within(document.querySelector(`[data-focus="field:${id}"]`), column)
    within(document.querySelector('select'), column)
    const segments = [...document.querySelectorAll<HTMLElement>('[role="radio"]')]
    expect(segments.map((one) => one.textContent?.trim())).toEqual(['Not set', 'Yes', 'No'])
    // One line: every segment at the same top, inside the column.
    const tops = new Set(segments.map((one) => Math.round(box(one).top)))
    expect(tops.size).toBe(1)
    for (const one of segments) within(one, column)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(viewport)
  })
})
