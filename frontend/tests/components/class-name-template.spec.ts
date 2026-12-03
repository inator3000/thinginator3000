// A class's name template in the class editor (docs/reference/name-templates.md): typed
// with suggestions after a `{`, a token naming no field of the class said at
// once (and Save refused), a renamed field followed, and an example of the
// name it gives, from a thing of the class or from sample values.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const SERVER = '019f0000-0000-7000-8000-0000000000d1'
const field = (id: string, name: string, type: string, unit: string | null = null) => ({
  id,
  name,
  type,
  unit,
  required: false,
  min: 0,
  max: null,
  accepts_classes: [],
  default: null,
  follows: null,
  values_count: 0,
  slotted_count: 0,
})
const server = {
  id: SERVER,
  name: 'HDD',
  description: null,
  name_template: '{class} {maker} {Capacity}',
  name_template_unknown: [],
  fields: [field('f-size', 'Capacity', 'number', 'TB'), field('f-speed', 'Speed', 'text')],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the built-in classes' custom fields.
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  classes: vi.fn(),
  getClass: vi.fn(),
  getThing: vi.fn(),
  listThings: vi.fn(),
  updateClass: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.clearAllMocks()
  api.classes.mockResolvedValue({ items: [server] })
  api.getClass.mockResolvedValue({ ...server })
  api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
  api.updateClass.mockImplementation(async (_id: string, payload: Record<string, unknown>) => ({
    ...server,
    ...payload,
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${SERVER}`)
  wrapper = mount(
    {
      template: '<router-view />',
    },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
}

function templateInput(): HTMLInputElement {
  return document.querySelector<HTMLInputElement>('[data-testid="name-template"] input')!
}
const preview = () => document.querySelector('[data-testid="template-preview"]')?.textContent
const options = () =>
  [...document.querySelectorAll('[data-testid="name-template"] [role="option"]')].map((node) =>
    node.textContent?.trim(),
  )
const saveButton = () =>
  [...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Save changes')

async function typeTemplate(value: string, caret = value.length) {
  const input = templateInput()
  input.focus()
  input.value = value
  input.setSelectionRange(caret, caret)
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

it('shows the saved template and names a thing of the class with it', async () => {
  api.listThings.mockResolvedValue({
    items: [
      { id: 't1', name: 'Backup disk', missing_required: [], tags: [], classes: [], path: [] },
    ],
    next_cursor: null,
    has_more: false,
    total: 1,
  })
  api.getThing.mockResolvedValue({
    id: 't1',
    name: 'Backup disk',
    manufacturer: 'Seagate',
    model: null,
    serial_number: null,
    applied_classes: [{ id: SERVER, fields: [{ id: 'f-size', value: '8' }] }],
  })
  await open()
  expect(templateInput().value).toBe('{class} {maker} {Capacity}')
  expect(preview()).toBe('HDD Seagate 8 TB')
  await typeTemplate('{Capacity} {class}')
  expect(preview()).toBe('8 TB HDD')
})

it('suggests the tokens after a {, and puts the picked one in', async () => {
  await open()
  await typeTemplate('{class} {')
  expect(options()).toEqual(['{class}', '{maker}', '{model}', '{serial}', '{Capacity}', '{Speed}'])
  await typeTemplate('{class} {sp')
  expect(options()).toEqual(['{Speed}'])
  templateInput().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
  await flushPromises()
  expect(templateInput().value).toBe('{class} {Speed}')
  expect(options()).toEqual([])
})

it('says at once which tokens name no field, and does not save them', async () => {
  await open()
  await typeTemplate('{class} {Rpm}')
  const field = templateInput().closest('.ik-field')
  expect(field?.textContent).toContain('{Rpm} is not a field of this class')
  expect(templateInput().getAttribute('aria-invalid')).toBe('true')
  saveButton()?.click()
  await flushPromises()
  expect(api.updateClass).not.toHaveBeenCalled()
})

it('follows a renamed field and saves the template with the class', async () => {
  await open()
  const capacity = [...document.querySelectorAll<HTMLInputElement>('input')].find(
    (input) => input.value === 'Capacity',
  )!
  capacity.value = 'Size'
  capacity.dispatchEvent(new Event('input'))
  await flushPromises()
  expect(templateInput().value).toBe('{class} {maker} {Size}')
  saveButton()?.click()
  await flushPromises()
  expect(api.updateClass.mock.calls[0]?.[1]).toMatchObject({
    name_template: '{class} {maker} {Size}',
  })
})

it('with no thing of the class, names sample values', async () => {
  await open()
  expect(preview()).toBe('HDD Acme 2 TB')
  await typeTemplate('')
  // Empty: the default template.
  expect(templateInput().placeholder).toBe('{class} {maker} {model}')
  expect(preview()).toBe('HDD Acme X100')
})

// A field's Name input, found by the name it shows now.
const nameInput = (value: string) =>
  [...document.querySelectorAll<HTMLInputElement>('input')].find((input) => input.value === value)!

// Types into a field's name one keystroke at a time: `steps` are the values it passes.
async function keystrokes(input: HTMLInputElement, steps: string[]) {
  for (const value of steps) {
    input.value = value
    input.dispatchEvent(new Event('input'))
    await flushPromises()
  }
}
const typing = (text: string) => [...text].map((_, i) => text.slice(0, i + 1))
const backspacing = (from: string, to: string) =>
  [...Array(from.length - to.length).keys()].map((i) => from.slice(0, from.length - i - 1))

function withFields(template: string, ...names: string[]) {
  const cls = {
    ...server,
    name_template: template,
    fields: names.map((name, i) => field(`f-${i}`, name, 'text')),
  }
  api.classes.mockResolvedValue({ items: [cls] })
  api.getClass.mockResolvedValue(cls)
}

it('typing a field name through another field’s name leaves that field’s tokens alone', async () => {
  await open()
  // Speed overtyped, one key at a time, with "Capacity 2".
  await keystrokes(nameInput('Speed'), typing('Capacity 2'))
  expect(templateInput().value).toBe('{class} {maker} {Capacity}')
  saveButton()?.click()
  await flushPromises()
  expect(api.updateClass.mock.calls[0]?.[1]).toMatchObject({
    name_template: '{class} {maker} {Capacity}',
  })
})

it('a renamed field’s tokens follow it however it is typed', async () => {
  withFields('{RAM} {Speed}', 'RAM', 'Speed')
  await open()
  await keystrokes(nameInput('Speed'), typing('RAM speed'))
  expect(templateInput().value).toBe('{RAM} {RAM speed}')
})

it('backspacing a field name through another field’s name keeps both fields’ tokens', async () => {
  withFields('{Size} {Size B}', 'Size', 'Size B')
  await open()
  await keystrokes(nameInput('Size B'), [...backspacing('Size B', 'S'), 'Sz'])
  expect(templateInput().value).toBe('{Size} {Sz}')
})

it('backspacing a field name through a built-in token keeps the field’s tokens', async () => {
  withFields('{class} {Model year}', 'Model year')
  await open()
  await keystrokes(nameInput('Model year'), [...backspacing('Model year', ''), ...typing('Year')])
  expect(templateInput().value).toBe('{class} {Year}')
  expect(templateInput().getAttribute('aria-invalid')).not.toBe('true')
})

it('a thing it cannot read for the example still leaves the class’s things listed', async () => {
  api.listThings.mockResolvedValue({
    items: [
      { id: 't1', name: 'Backup disk', missing_required: [], tags: [], classes: [], path: [] },
    ],
    next_cursor: null,
    has_more: false,
    total: 1,
  })
  api.getThing.mockRejectedValue(new Error('gone'))
  await open()
  expect(document.body.textContent).toContain('Backup disk')
  expect(preview()).toBe('HDD Acme 2 TB')
})

it('two fields swapping names keep their own tokens, overtyped', async () => {
  withFields('{Capacity} {Speed}', 'Capacity', 'Speed')
  await open()
  const [capacity, speed] = [nameInput('Capacity'), nameInput('Speed')]
  await keystrokes(capacity, typing('Speed'))
  await keystrokes(speed, typing('Capacity'))
  expect(templateInput().value).toBe('{Speed} {Capacity}')
})

it('two fields swapping names keep their own tokens, backspaced', async () => {
  withFields('{Front} {Back}', 'Front', 'Back')
  await open()
  const [front, back] = [nameInput('Front'), nameInput('Back')]
  await keystrokes(front, [...backspacing('Front', ''), ...typing('Back')])
  await keystrokes(back, [...backspacing('Back', ''), ...typing('Front')])
  expect(templateInput().value).toBe('{Back} {Front}')
})

it('a field renamed to a name another field gives up takes its own tokens there', async () => {
  withFields('{Size} {Weight} {Mass}', 'Size', 'Weight', 'Mass')
  await open()
  const [weight, mass] = [nameInput('Weight'), nameInput('Mass')]
  await keystrokes(weight, typing('Mass'))
  await keystrokes(mass, [...backspacing('Mass', ''), ...typing('Volume')])
  expect(templateInput().value).toBe('{Size} {Mass} {Volume}')
})

// A name pasted in whole: one change, no name on the way.
async function paste(input: HTMLInputElement, value: string) {
  await keystrokes(input, [value])
}

it('two fields swapping names keep their own tokens, pasted', async () => {
  withFields('{Capacity} {Speed}', 'Capacity', 'Speed')
  await open()
  const [capacity, speed] = [nameInput('Capacity'), nameInput('Speed')]
  await paste(capacity, 'Speed')
  await paste(speed, 'Capacity')
  expect(templateInput().value).toBe('{Speed} {Capacity}')
})

it('two fields swapping names one letter apart keep their own tokens', async () => {
  withFields('{Size} {Sizes}', 'Size', 'Sizes')
  await open()
  const [size, sizes] = [nameInput('Size'), nameInput('Sizes')]
  await keystrokes(size, ['Sizes'])
  await keystrokes(sizes, ['Size'])
  expect(templateInput().value).toBe('{Sizes} {Size}')
})

it('a field renamed to the name another field’s tokens wait at keeps its own tokens', async () => {
  withFields('{Capacity} {Speed}', 'Capacity', 'Speed')
  await open()
  const [capacity, speed] = [nameInput('Capacity'), nameInput('Speed')]
  // Capacity's tokens wait at {Spee} while Speed is called Speed.
  await keystrokes(capacity, typing('Speed'))
  await keystrokes(speed, ['Spee'])
  expect(templateInput().value).toBe('{Speed} {Spee}')
})

it('three fields passing their names round keep their own tokens', async () => {
  withFields('{A} {B} {C}', 'A', 'B', 'C')
  await open()
  const [a, b, c] = [nameInput('A'), nameInput('B'), nameInput('C')]
  await paste(a, 'B')
  await paste(b, 'C')
  await paste(c, 'A')
  expect(templateInput().value).toBe('{B} {C} {A}')
})

it('two fields given the same name keep their own tokens until one is renamed', async () => {
  withFields('{A} {B} {C}', 'A', 'B', 'C')
  await open()
  const [a, b, c] = [nameInput('A'), nameInput('B'), nameInput('C')]
  await paste(a, 'C')
  await paste(b, 'C')
  await paste(c, 'D')
  expect(templateInput().value).toBe('{A} {B} {D}')
  await paste(b, 'B2')
  expect(templateInput().value).toBe('{C} {B2} {D}')
})

it('a field waiting for a name keeps the next one in the chain waiting too', async () => {
  withFields('{Alpha} {Beta} {Gamma}', 'Alpha', 'Beta', 'Gamma')
  await open()
  const [alpha, beta, gamma] = [nameInput('Alpha'), nameInput('Beta'), nameInput('Gamma')]
  await paste(gamma, '')
  // Beta waits: Gamma's tokens still carry its new name. So Alpha waits for Beta's.
  await paste(beta, 'Gamma')
  await paste(alpha, 'Beta')
  expect(templateInput().value).toBe('{Alpha} {Beta} {Gamma}')
  await paste(gamma, 'Delta')
  expect(templateInput().value).toBe('{Beta} {Gamma} {Delta}')
})

it('with no thing of the class, names a choice field by its first option', async () => {
  const cls = {
    ...server,
    name_template: '{class} {Color}',
    fields: [{ ...field('f-color', 'Color', 'choice'), options: ['Red', 'Blue'] }],
  }
  api.classes.mockResolvedValue({ items: [cls] })
  api.getClass.mockResolvedValue(cls)
  await open()
  expect(preview()).toBe('HDD Red')
})

// A class that extends another: its template may name the fields it gets from
// that class, as the server takes it (docs/reference/name-templates.md).
it('saves a template that names a field the class gets from the class it extends', async () => {
  const PARENT = '019f0000-0000-7000-8000-0000000000d0'
  const disk = { ...server, id: PARENT, name: 'Disk', name_template: null }
  const ssd = {
    ...server,
    name: 'SSD',
    parent: { id: PARENT, name: 'Disk' },
    name_template: '{class}',
    fields: [field('f-cells', 'Cells', 'text')],
    inherited_fields: disk.fields.map((own) => ({
      ...own,
      from_class: { id: PARENT, name: 'Disk' },
    })),
  }
  api.classes.mockResolvedValue({ items: [disk, ssd] })
  api.getClass.mockResolvedValue({ ...ssd })
  await open()
  await typeTemplate('{class} {Capacity}')
  expect(templateInput().getAttribute('aria-invalid')).not.toBe('true')
  saveButton()?.click()
  await flushPromises()
  expect(api.updateClass.mock.calls[0]?.[1]).toMatchObject({ name_template: '{class} {Capacity}' })
})

it('names a thing of the class with the values of the fields it gets from the classes it extends', async () => {
  const ITEM = '019f0000-0000-7000-8000-0000000000a0'
  const CABLE = '019f0000-0000-7000-8000-0000000000a1'
  const from = (id: string, name: string) => ({ id, name })
  const item = {
    ...server,
    id: ITEM,
    name: 'Item',
    name_template: null,
    fields: [field('g1', 'Color', 'text')],
  }
  const cable = {
    ...server,
    id: CABLE,
    name: 'Cable',
    parent: from(ITEM, 'Item'),
    name_template: null,
    fields: [field('p1', 'Size', 'text')],
    inherited_fields: [{ ...field('g1', 'Color', 'text'), from_class: from(ITEM, 'Item') }],
  }
  const usb = {
    ...server,
    name: 'USB cable',
    parent: from(CABLE, 'Cable'),
    name_template: '{class} {Length} {Type} {Color} {Size}',
    fields: [field('c1', 'Length', 'text'), field('c2', 'Type', 'text')],
    inherited_fields: [
      { ...field('g1', 'Color', 'text'), from_class: from(ITEM, 'Item') },
      { ...field('p1', 'Size', 'text'), from_class: from(CABLE, 'Cable') },
    ],
  }
  api.classes.mockResolvedValue({ items: [item, cable, usb] })
  api.getClass.mockResolvedValue({ ...usb })
  api.listThings.mockResolvedValue({
    items: [
      { id: 't1', name: 'Desk cable', missing_required: [], tags: [], classes: [], path: [] },
    ],
    next_cursor: null,
    has_more: false,
    total: 1,
  })
  // Each class the thing counts as keeps its own fields' values in its own block.
  api.getThing.mockResolvedValue({
    id: 't1',
    name: 'Desk cable',
    manufacturer: null,
    model: null,
    serial_number: null,
    applied_classes: [
      { id: ITEM, fields: [{ id: 'g1', value: 'Red' }] },
      { id: CABLE, fields: [{ id: 'p1', value: 'Thick' }] },
      {
        id: SERVER,
        fields: [
          { id: 'c1', value: '2m' },
          { id: 'c2', value: 'USB-C' },
        ],
      },
    ],
  })
  await open()
  expect(preview()).toBe('USB cable 2m USB-C Red Thick')
  saveButton()?.click()
  await flushPromises()
  expect(api.updateClass).not.toHaveBeenCalled()
  await typeTemplate('{class} {Size} {Color} {Length}')
  saveButton()?.click()
  await flushPromises()
  expect(api.updateClass.mock.calls[0]?.[1]).toMatchObject({
    name_template: '{class} {Size} {Color} {Length}',
  })
})
