// How a class's field rows sit, in Chromium with the kit's and the app's
// styles at a desktop's width: a field turned into an item slot keeps its
// row's height (the Required switch stays where it was, on while the
// Required count asks for any), the rows' ⋮ menus are frameless at rest
// as a row's icon action is, and in a built-in class's Order card Alt+↑ /
// Alt+↓ move a field with the focus going along. A slot's Required count
// shows its digits whole.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { defineComponent, h, ref } from 'vue'
import BuiltinOrderCard from '../../src/components/BuiltinOrderCard.vue'
import ClassFieldsCard from '../../src/components/ClassFieldsCard.vue'
import type { DraftPlace } from '../../src/lib/builtin'
import { emptyField, type FieldDraft } from '../../src/lib/classes'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** The fields card as the class editor's form column holds it. */
function fieldsCard(
  fields: FieldDraft[],
  width: number,
  acceptsOptions: { label: string; value: string }[] = [],
  readonly = false,
) {
  const model = ref(fields)
  const Host = defineComponent({
    setup: () => () =>
      h('div', { style: `width: ${width}px; padding: 16px` }, [
        h(ClassFieldsCard, {
          fields: model.value,
          'onUpdate:fields': (value: FieldDraft[]) => (model.value = value),
          errors: {},
          empty: 'No fields',
          acceptsOptions,
          readonly,
        }),
      ]),
  })
  wrapper = mount(Host, { attachTo: document.body })
  return model
}

const rows = () => [...document.querySelectorAll<HTMLElement>('[data-field-row]')]
const height = (node: HTMLElement | undefined) => node?.getBoundingClientRect().height ?? 0

// At 680px a number field's own switch wraps its words (unit, default and
// switch share the line); a text field's row is the one a new field starts as.
describe.each([
  [850, ['text', 'number']],
  [680, ['text']],
] as const)('a class field row, %ipx wide', (width, like) => {
  it('shows a slot’s Required count whole, between its stepper’s buttons', async () => {
    await page.viewport(1280, 900)
    fieldsCard([{ ...emptyField('item'), name: 'RAM', min: 100, max: null }], width)
    await flushPromises()
    const input = rows()[0]?.querySelector<HTMLInputElement>('input[aria-label="Required count"]')
    expect(input?.value).toBe('100')
    // The digits fit in the box: none is cut off at its edge.
    expect(input?.scrollWidth).toBeLessThanOrEqual(input?.clientWidth ?? 0)
    expect(input?.clientWidth).toBeGreaterThan(20)
    const max = rows()[0]?.querySelector<HTMLInputElement>('input[aria-label="Maximum count"]')
    max!.value = '1000'
    expect(max?.scrollWidth).toBeLessThanOrEqual(max?.clientWidth ?? 0)
    max!.value = ''
    // "No limit" is a placeholder: measured by its own text against the box.
    const words = document.createElement('span')
    words.textContent = max?.placeholder ?? ''
    words.style.font = getComputedStyle(max!).font
    document.body.append(words)
    expect(words.getBoundingClientRect().width).toBeLessThanOrEqual(max?.clientWidth ?? 0)
    words.remove()
  })

  it('keeps its height as an item slot, the Required switch in its place, on for its count', async () => {
    await page.viewport(1280, 900)
    fieldsCard(
      [
        { ...emptyField('text'), name: 'Hostname' },
        { ...emptyField('number'), name: 'Rack units', unit: 'U' },
        { ...emptyField('item'), name: 'RAM', min: 1 },
      ],
      width,
    )
    await flushPromises()
    const [text, number, slot] = rows()
    expect(height(slot)).toBeGreaterThan(0)
    for (const kind of like) {
      const value = kind === 'text' ? text : number
      expect(Math.abs(height(slot) - height(value)), kind).toBeLessThan(0.5)
    }

    const toggle = slot?.querySelector<HTMLElement>('[role="switch"]')
    expect(toggle).not.toBeNull()
    expect(toggle?.closest('.ik-toggle-field')?.textContent).toContain('Required')
    expect(toggle?.closest('.ik-toggle-field')?.textContent).toContain('Needs 1 or more')
    expect((toggle as HTMLButtonElement | HTMLInputElement | null)?.disabled).toBe(false)
    expect(
      toggle?.getAttribute('aria-checked') ?? String((toggle as HTMLInputElement).checked),
    ).toBe('true')
    // The switch stands at the row's end, as a value field's does.
    const end = (node: Element | null | undefined) => node?.getBoundingClientRect().right ?? 0
    const valueToggle = text?.querySelector('.ik-toggle-field')
    expect(Math.abs(end(toggle?.closest('.ik-toggle-field')) - end(valueToggle))).toBeLessThan(0.5)
  })

  // The longest counts a slot's switch can say stay on its one line:
  // Required goes up to 100 and Max up to 1000.
  it('keeps its height with the longest count its Required switch can say', async () => {
    await page.viewport(1280, 900)
    fieldsCard(
      [
        { ...emptyField('text'), name: 'Hostname' },
        { ...emptyField('item'), name: 'RAM', min: 100, max: null },
        { ...emptyField('item'), name: 'Disks', min: 100, max: 100 },
        { ...emptyField('item'), name: 'Fans', min: 100, max: 1000 },
      ],
      width,
    )
    await flushPromises()
    const [text, ...slots] = rows()
    expect(slots).toHaveLength(3)
    for (const slot of slots) {
      const words = slot.querySelector('.c-field__slot .ik-toggle-field')?.textContent ?? ''
      expect(Math.abs(height(slot) - height(text)), words).toBeLessThan(0.5)
    }
  })

  it('keeps a text field’s height as a slot accepting seven classes, the rest behind “+N”', async () => {
    await page.viewport(1280, 900)
    const classes = ['Server', 'RAM', 'Motherboard', 'GPU', 'CPU', 'HDD', 'SSD (this class)']
    const options = classes.map((label, index) => ({ label, value: `c${index}` }))
    const errors: string[] = []
    const onError = (event: ErrorEvent) => errors.push(event.message)
    window.addEventListener('error', onError)
    fieldsCard(
      [
        { ...emptyField('text'), name: 'Hostname' },
        { ...emptyField('item'), name: 'Disks', accepts: options.map((option) => option.value) },
      ],
      width,
      options,
    )
    await flushPromises()
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    window.removeEventListener('error', onError)
    expect(errors.filter((message) => message.includes('ResizeObserver'))).toEqual([])
    const [text, slot] = rows()
    expect(Math.abs(height(slot) - height(text))).toBeLessThan(0.5)
    // The chips drawn and the ones named by "+N" are the seven, in order,
    // and nothing beside the row moved for them (no ResizeObserver loop).
    const control = slot?.querySelector('[aria-label="Accepted classes"]')?.closest('.ik-combo')
    const drawn = [...(control?.querySelectorAll('.ik-combo__chip-label') ?? [])]
      .filter((label) => label.checkVisibility({ visibilityProperty: true }))
      .map((label) => label.textContent)
    const more = [...(control?.querySelectorAll<HTMLElement>('[title]') ?? [])].find((node) =>
      /^\d+ more: /.test(node.title),
    )
    // At 680px the Accepts box is 100px wide: "+7" alone, every name in its tooltip.
    if (width === 850) expect(drawn.length).toBeGreaterThan(0)
    expect(drawn.length).toBeLessThan(classes.length)
    expect(drawn).toEqual(classes.slice(0, drawn.length))
    const hidden = classes.slice(drawn.length)
    expect(more?.title).toBe(`${hidden.length} more: ${hidden.join(', ')}`)
  })
})

describe.each([850, 390])('a field’s copy and follow notes, %ipx wide', (width) => {
  it('keep each button on one line, both in one column of the same width', async () => {
    await page.viewport(Math.max(width + 40, 420), 900)
    const source = { field_id: null, column: 'model', name: 'Motherboard → BIOS Version' }
    fieldsCard(
      [
        {
          ...emptyField('text'),
          name: 'BIOS',
          follows: source,
          copyFrom: source,
          copyValues: true,
        },
      ],
      width,
    )
    await flushPromises()
    const buttons = [...(rows()[0]?.querySelectorAll<HTMLElement>('button') ?? [])].filter(
      (button) => /^Stop (copying|following)$/.test(button.textContent?.trim() ?? ''),
    )
    expect(buttons.map((button) => button.textContent?.trim())).toEqual([
      'Stop copying',
      'Stop following',
    ])
    const [copy, follow] = buttons.map((button) => button.getBoundingClientRect())
    // Neither label wraps: a button is as tall as a one-line button.
    expect(Math.abs(copy.height - follow.height)).toBeLessThan(0.5)
    expect(copy.height).toBeLessThan(40)
    // One column: the same left and right edge, at the row's end.
    expect(Math.abs(copy.left - follow.left)).toBeLessThan(0.5)
    expect(Math.abs(copy.right - follow.right)).toBeLessThan(0.5)
    const row = rows()[0]?.getBoundingClientRect()
    expect(row && row.right - copy.right).toBeLessThan(40)
    // Each button sits beside its own words, not under them.
    for (const button of buttons) {
      const words = button.previousElementSibling?.getBoundingClientRect()
      const box = button.getBoundingClientRect()
      expect(words && box.left - words.right).toBeGreaterThanOrEqual(0)
      expect(words && box.top - words.bottom).toBeLessThan(0)
    }
  })
})

describe('a read-only field’s copy and follow notes', () => {
  it('give each note the full width of the words’ column', async () => {
    await page.viewport(1280, 900)
    const source = { field_id: null, column: 'model', name: 'Motherboard → BIOS Version' }
    fieldsCard(
      [
        {
          ...emptyField('text'),
          name: 'BIOS',
          follows: source,
          copyFrom: source,
          copyValues: true,
        },
      ],
      850,
      [],
      true,
    )
    await flushPromises()
    const notes = [...(rows()[0]?.querySelectorAll<HTMLElement>('span') ?? [])].filter((span) =>
      /^(Copies values from|Follows) /.test(span.textContent?.trim() ?? ''),
    )
    expect(notes).toHaveLength(2)
    const [copy, follow] = notes.map((note) => note.getBoundingClientRect())
    expect(Math.abs(copy.left - follow.left)).toBeLessThan(0.5)
    expect(Math.abs(copy.width - follow.width)).toBeLessThan(0.5)
    expect(copy.width).toBeGreaterThan(600)
  })
})

describe('the ⋮ of a field row', () => {
  const frame = (node: Element) => {
    const style = getComputedStyle(node)
    return { width: style.borderTopWidth, color: style.borderTopColor }
  }
  const frameless = (node: Element) => {
    const { color } = frame(node)
    // No frame: a border, if any, the colour of nothing.
    return color === 'rgba(0, 0, 0, 0)' || color === 'transparent'
  }

  it('is frameless at rest in the fields card, as a row’s icon action is', async () => {
    await page.viewport(1280, 900)
    fieldsCard([{ ...emptyField('text'), name: 'Hostname' }], 850)
    await flushPromises()
    const triggers = [
      ...document.querySelectorAll('button.ik-action-menu__trigger[aria-label="Field actions"]'),
    ]
    expect(triggers).toHaveLength(1)
    expect(triggers.every(frameless)).toBe(true)
  })

  it('is frameless at rest in the Order card too', async () => {
    await page.viewport(1280, 900)
    const places: DraftPlace[] = [
      { kind: 'builtin', key: 'manufacturer', name: 'Manufacturer', type: 'text', hidden: false },
      { kind: 'builtin', key: 'model', name: 'Model', type: 'text', hidden: false },
    ] as DraftPlace[]
    wrapper = mount(BuiltinOrderCard, {
      props: { places, blockName: 'Details' },
      attachTo: document.body,
    })
    await flushPromises()
    const triggers = [
      ...document.querySelectorAll('button.ik-action-menu__trigger[aria-label$=": move"]'),
    ]
    expect(triggers).toHaveLength(2)
    expect(triggers.every(frameless)).toBe(true)
  })
})

describe('the Order card of a built-in class', () => {
  it('moves a field with Alt+↓ and Alt+↑ in its row, the focus going with it', async () => {
    await page.viewport(1280, 900)
    const places = ref<DraftPlace[]>(
      ['Manufacturer', 'Model', 'Serial number'].map((name) => ({
        kind: 'builtin',
        key: name.toLowerCase(),
        name,
        type: 'text',
        hidden: false,
      })) as DraftPlace[],
    )
    const Host = defineComponent({
      setup: () => () =>
        h(BuiltinOrderCard, {
          places: places.value,
          blockName: 'Details',
          'onUpdate:order': (order: string[]) => {
            places.value = order.map(
              (key) => places.value.find((place) => place.key === key) as DraftPlace,
            )
          },
        }),
    })
    wrapper = mount(Host, { attachTo: document.body })
    await flushPromises()
    const names = () =>
      [...document.querySelectorAll('[data-order-row] .t-strong')].map((node) => node.textContent)

    const menu = document.querySelector<HTMLElement>('[aria-label="Manufacturer: move"]')
    menu?.focus()
    await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
    await flushPromises()
    expect(names()).toEqual(['Model', 'Manufacturer', 'Serial number'])
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Manufacturer: move')
    // No menu opened by the move.
    expect(menu?.getAttribute('aria-expanded')).toBe('false')

    await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
    await flushPromises()
    expect(names()).toEqual(['Model', 'Serial number', 'Manufacturer'])
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Manufacturer: move')

    await userEvent.keyboard('{Alt>}{ArrowUp}{/Alt}')
    await flushPromises()
    expect(names()).toEqual(['Model', 'Manufacturer', 'Serial number'])
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Manufacturer: move')
  })
})
