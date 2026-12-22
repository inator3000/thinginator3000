// Edit N things, from the Things page's selection bar: one form over the
// Things picked (or every Thing the search finds, "Select all 9"). It opens
// with what they share, field by field: a value all of them have, or
// "Mixed · keep"; a field left alone stays as each Thing has it. Set and
// Clear per field, tags added and removed, a name template, and the fields
// of the classes all of them carry. Preview asks the server what the edit
// would do, Thing by Thing (was → will be), and names those it cannot be
// applied to; Apply sends the same edit, and the toast's Undo puts them all
// back.
import { ApiError } from '@inator3000/ui-kit/api'
import { ConfirmHost, clearToasts, Toaster, toasts as toastQueue } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
  })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  lists: vi.fn(),
  bulkEditThings: vi.fn(),
  undoBulkEdit: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import { resetTagLooks, tagColorCss } from '../../src/lib/tagLooks'
import ThingsView from '../../src/views/things/ThingsView.vue'

const id = (name: string) => `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`
const thing = (name: string) => ({
  id: id(name),
  parent_id: null,
  name,
  asset_id: null,
  asset_label: null,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [],
  children_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields: {},
})
const NAMES = ['amp', 'box', 'cable', 'drone']
const page = (total = NAMES.length) => ({
  items: NAMES.map(thing),
  next_cursor: null,
  has_more: false,
  total,
})
const field = (key: string, label: string, value: string | null = null, mixed = false) => ({
  key,
  label,
  value,
  mixed,
})
const RAM = '019f0000-0000-7000-8000-00000000a0a0'
const SUMMARY = {
  fields: [
    field('name', 'Name', null, true),
    field('status', 'Status', 'owned'),
    field('notes', 'Notes'),
    field('quantity', 'Quantity', '1'),
    field('manufacturer', 'Manufacturer', null, true),
    field('model', 'Model', 'X1'),
    field('serial_number', 'Serial number'),
    field('purchased_at', 'Bought on'),
    field('price', 'Price'),
    field('currency', 'Currency'),
    field('vendor', 'Shop', 'Hardware'),
    field('link', 'Link'),
    field('warranty_until', 'Warranty until'),
  ],
  tags: [
    { name: 'red', count: 1 },
    { name: 'tools', count: 2 },
  ],
  classes: [
    {
      id: '019f0000-0000-7000-8000-00000000c1a5',
      name: 'Server',
      fields: [{ id: RAM, name: 'RAM', type: 'number', unit: 'GB', value: null, mixed: true }],
    },
  ],
}
const answer = (extra: Record<string, unknown> = {}) => ({
  count: 2,
  changing: 0,
  unchanged: 2,
  rows: [],
  more_rows: 0,
  conflicts: [],
  more_conflicts: 0,
  summary: null,
  edit_id: null,
  ...extra,
})
const PREVIEW_ROWS = [
  {
    id: id('amp'),
    name: 'amp',
    asset_label: null,
    changes: [
      { key: 'manufacturer', label: 'Manufacturer', was: 'Bosch', will_be: 'Makita' },
      { key: 'model', label: 'Model', was: 'X1', will_be: null },
    ],
  },
  {
    id: id('cable'),
    name: 'cable',
    asset_label: null,
    changes: [{ key: 'manufacturer', label: 'Manufacturer', was: null, will_be: 'Makita' }],
  },
]

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  clearToasts()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue(page())
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.bulkEditThings.mockImplementation(async (body: { dry_run?: boolean; edit?: object }) => {
    if (body.dry_run && !body.edit) return answer({ summary: SUMMARY })
    if (body.dry_run) return answer({ changing: 2, unchanged: 0, rows: PREVIEW_ROWS })
    return answer({ changing: 2, unchanged: 0, rows: PREVIEW_ROWS, edit_id: 'e1' })
  })
  api.undoBulkEdit.mockResolvedValue({ restored: 2, gone: 0 })
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  clearToasts()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
async function open() {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { render: () => h('p', 'thing page') } },
    ],
  })
  await router.push('/things')
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost), h(Toaster)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await settle()
}

const button = (text: string, root: ParentNode = document) =>
  [...root.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )
const row = (name: string) =>
  [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')].find(
    (one) => one.querySelector('.t-tree__label')?.textContent?.trim() === name,
  )
const bar = () => document.querySelector<HTMLElement>('.ik-selection-bar')
const dialog = () => document.querySelector<HTMLElement>('dialog[open]')
const toasts = () =>
  [...document.querySelectorAll('.ik-toast__text')].map((one) => one.textContent?.trim())
function click(element: HTMLElement | undefined | null) {
  expect(element).toBeTruthy()
  element?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
}
function type(element: HTMLInputElement | HTMLTextAreaElement | null | undefined, text: string) {
  expect(element).toBeTruthy()
  if (!element) return
  element.value = text
  element.dispatchEvent(new Event('input', { bubbles: true }))
}
// A field's row in the form, by its label.
const fieldRow = (label: string) =>
  [...(dialog()?.querySelectorAll<HTMLElement>('.t-bulk-edit__field') ?? [])].find(
    (one) => one.querySelector('.t-bulk-edit__label')?.textContent?.trim() === label,
  )
const stateOf = (label: string) =>
  fieldRow(label)?.querySelector('.t-bulk-edit__state')?.textContent?.trim()
const inputOf = (label: string) =>
  fieldRow(label)?.querySelector<HTMLInputElement | HTMLTextAreaElement>('input, textarea')

async function editing(...names: string[]) {
  await open()
  click(button('Select'))
  await flushPromises()
  for (const name of names) click(row(name))
  await flushPromises()
  click(button('Edit', bar() ?? document))
  await settle()
}

describe('Edit N things', () => {
  it('opens with what the picked share: a value all of them have, else Mixed · keep', async () => {
    await editing('amp', 'cable')
    expect(dialog()?.querySelector('h2')?.textContent).toBe('Edit 2 things')
    expect(api.bulkEditThings).toHaveBeenCalledWith({
      ids: [id('amp'), id('cable')],
      dry_run: true,
    })
    expect(stateOf('Manufacturer')).toBe('Mixed · keep')
    expect(stateOf('Model')).toBe('X1 · keep')
    expect(stateOf('Serial number')).toBe('Empty · keep')
    expect(stateOf('Name')).toBe('Mixed · keep')
    // Tags with how many carry each; the classes all of them carry, with their fields.
    expect(dialog()?.textContent).toContain('tools · 2')
    expect(fieldRow('RAM')).toBeTruthy()
    expect(stateOf('RAM')).toBe('Mixed · keep')
    // Nothing named yet: nothing to preview.
    expect(button('Preview', dialog() ?? document)?.disabled).toBe(true)
  })

  it('draws the things’ tags in their colours, and one to remove in the danger tone', async () => {
    resetTagLooks()
    api.tags.mockResolvedValue([
      { id: 'tg1', name: 'Tools', things_count: 2, parent_id: null, icon: null, color: 'teal' },
      { id: 'tg2', name: 'red', things_count: 1, parent_id: null, icon: null, color: null },
    ])
    await editing('amp', 'cable')
    await settle()
    const chip = (name: string) =>
      [...(dialog()?.querySelectorAll<HTMLElement>('.t-bulk-edit__tag .ik-chip') ?? [])].find(
        (one) => one.textContent?.trim().startsWith(name),
      )
    expect(chip('tools')?.style.getPropertyValue('--ik-chip-color')).toBe(tagColorCss('teal'))
    expect(chip('tools')?.textContent).toContain('· 2')
    expect(chip('red')?.style.getPropertyValue('--ik-chip-color')).toBe('')
    click(button('Remove tools', dialog() ?? document))
    await flushPromises()
    expect(chip('tools')?.classList.contains('ik-chip--danger')).toBe(true)
  })

  it('Set and Clear go into the preview (was → will be), Apply sends the same edit, and Undo puts it back', async () => {
    await editing('amp', 'cable')
    click(button('Set Manufacturer', dialog() ?? document))
    await flushPromises()
    type(inputOf('Manufacturer'), 'Makita')
    click(button('Clear Model', dialog() ?? document))
    await flushPromises()
    expect(stateOf('Model')).toBe('Will be cleared')
    click(button('Remove red', dialog() ?? document))
    type(dialog()?.querySelector<HTMLInputElement>('input[aria-label="Add tags"]'), 'shed, garage')
    click(button('Set RAM', dialog() ?? document))
    await flushPromises()
    type(inputOf('RAM'), '64')
    await flushPromises()

    click(button('Preview', dialog() ?? document))
    await settle()
    const edit = {
      set: { manufacturer: 'Makita' },
      clear: ['model'],
      add_tags: ['shed', 'garage'],
      remove_tags: ['red'],
      field_values: [{ field_id: RAM, value: '64' }],
    }
    expect(api.bulkEditThings).toHaveBeenLastCalledWith({
      ids: [id('amp'), id('cable')],
      edit,
      dry_run: true,
    })
    const preview = dialog()?.textContent ?? ''
    expect(preview).toContain('Bosch → Makita')
    expect(preview).toContain('X1 → empty')
    expect(preview).toContain('empty → Makita')

    click(button('Apply to 2', dialog() ?? document))
    await settle()
    expect(api.bulkEditThings).toHaveBeenLastCalledWith({ ids: [id('amp'), id('cable')], edit })
    expect(dialog()).toBeNull()
    expect(bar()).toBeNull()
    expect(toasts()).toContain('Edited 2 things')
    // Undo is the only way back: its toast stays until dismissed, so a
    // keyboard user who Tabs to it last still finds it.
    expect(toastQueue.find((item) => item.text === 'Edited 2 things')?.duration).toBe(0)
    const loads = api.listThings.mock.calls.length

    // Pressed in another workspace, it is undone in the one it was made in.
    const edited = String(workspaceStore.activeWorkspaceId)
    workspaceStore.sync({
      workspaces: ['elsewhere', edited].map((one) => ({
        id: one,
        name: one,
        kind: 'shared',
        role: 'owner',
      })),
      default_workspace_id: 'elsewhere',
    } as never)
    workspaceStore.setActiveWorkspace('elsewhere')
    click(document.querySelector<HTMLElement>('.ik-toast__action'))
    await settle()
    expect(api.undoBulkEdit).toHaveBeenCalledWith('e1', {
      workspace: false,
      headers: { 'X-Workspace-ID': edited },
    })
    expect(toasts()).toContain('Put back 2 things')
    expect(api.listThings.mock.calls.length).toBeGreaterThan(loads)
  })

  it('names the things the edit cannot be applied to, and Apply waits until the edit changes', async () => {
    api.bulkEditThings.mockImplementation(async (body: { edit?: object }) =>
      body.edit
        ? answer({
            changing: 2,
            rows: PREVIEW_ROWS,
            conflicts: [
              {
                id: id('cable'),
                name: 'cable',
                code: 'thing.bulk_edit_name_invalid',
                message: 'The new name would be empty or longer than 200 characters',
              },
            ],
          })
        : answer({ summary: SUMMARY }),
    )
    await editing('amp', 'cable')
    click(button('Set Name', dialog() ?? document))
    await flushPromises()
    type(inputOf('Name'), '{name} spare')
    await flushPromises()
    expect(fieldRow('Name')?.textContent).toContain('{n}')
    click(button('Preview', dialog() ?? document))
    await settle()
    expect(dialog()?.textContent).toContain(
      '“cable”: The new name would be empty or longer than 200 characters',
    )
    expect(button('Apply to 2', dialog() ?? document)?.disabled).toBe(true)
    click(button('Back', dialog() ?? document))
    await flushPromises()
    expect(inputOf('Name')?.value).toBe('{name} spare')
  })

  it('over Select all, it edits by the search, less the Thing let go, with the count the preview found', async () => {
    api.listThings.mockResolvedValue(page(9))
    await open()
    const asked = api.listThings.mock.calls[0]?.[0] as { q?: string; within?: string }
    click(button('Select'))
    await flushPromises()
    click(button('Select all 9', bar() ?? document))
    await flushPromises()
    click(row('box'))
    await flushPromises()
    click(button('Edit', bar() ?? document))
    await settle()
    const search = { q: asked.q, within: asked.within }
    expect(api.bulkEditThings).toHaveBeenCalledWith({
      search,
      exclude_ids: [id('box')],
      count: 8,
      dry_run: true,
    })
    api.bulkEditThings.mockImplementation(async (body: { dry_run?: boolean }) =>
      answer({
        count: 7,
        changing: 7,
        unchanged: 0,
        rows: PREVIEW_ROWS,
        edit_id: body.dry_run ? null : 'e2',
      }),
    )
    click(button('Set Status', dialog() ?? document))
    await flushPromises()
    click(button('Preview', dialog() ?? document))
    await settle()
    // The search finds 7 now: the preview says so, and Apply goes with it.
    expect(dialog()?.textContent).toContain('7 things')
    click(button('Apply to 7', dialog() ?? document))
    await settle()
    expect(api.bulkEditThings).toHaveBeenLastCalledWith({
      search,
      exclude_ids: [id('box')],
      count: 7,
      edit: { status: 'owned' },
    })
    expect(toasts()).toContain('Edited 7 things')
  })

  it('when Apply finds another count now, nothing changed: it says so and previews the things found now', async () => {
    api.listThings.mockResolvedValue(page(9))
    await open()
    click(button('Select'))
    await flushPromises()
    click(button('Select all 9', bar() ?? document))
    await flushPromises()
    click(button('Edit', bar() ?? document))
    await settle()
    let found = 9
    api.bulkEditThings.mockImplementation(async (body: { dry_run?: boolean; count?: number }) => {
      if (!body.dry_run && body.count !== found)
        throw new ApiError(
          new Response(null, { status: 409 }),
          'Conflict',
          {
            detail: {
              code: 'thing.bulk_count_changed',
              message: `The search finds ${found} things now, not ${body.count}`,
              params: { count: found },
            },
          },
          'POST',
        )
      return answer({
        count: found,
        changing: found,
        unchanged: 0,
        rows: PREVIEW_ROWS,
        edit_id: body.dry_run ? null : 'e3',
      })
    })
    click(button('Set Status', dialog() ?? document))
    await flushPromises()
    click(button('Preview', dialog() ?? document))
    await settle()
    found = 10 // a Thing added meanwhile
    const sent = api.bulkEditThings.mock.calls.length
    click(button('Apply to 9', dialog() ?? document))
    await settle()
    // Refused, nothing changed: the dialog says so, asks the preview again
    // and offers to apply to the 10 found now.
    expect(dialog()).toBeTruthy()
    expect(dialog()?.textContent).toContain('finds 10 things now, not 9')
    expect(
      api.bulkEditThings.mock.calls.slice(sent).map(([body]) => body.dry_run ?? false),
    ).toEqual([false, true])
    expect(dialog()?.textContent).toContain('10 things')
    expect(toasts()).not.toContain('Edited 10 things')
    click(button('Apply to 10', dialog() ?? document))
    await settle()
    expect(api.bulkEditThings).toHaveBeenLastCalledWith(
      expect.objectContaining({ count: 10, edit: { status: 'owned' } }),
    )
    expect(toasts()).toContain('Edited 10 things')
  })

  it('takes a quantity only as a whole number from 0 to 1,000,000: anything else holds Preview and says why, on the box', async () => {
    await editing('amp', 'cable')
    // Another field set too: the quantity alone holds Preview, not an empty edit.
    click(button('Set Status', dialog() ?? document))
    click(button('Set Quantity', dialog() ?? document))
    await flushPromises()
    const preview = () => button('Preview', dialog() ?? document)
    for (const typed of ['two', '1.5', '-3', '1000001']) {
      type(inputOf('Quantity'), typed)
      await flushPromises()
      expect(preview()?.disabled, typed).toBe(true)
      const box = inputOf('Quantity')
      expect(box?.getAttribute('aria-invalid'), typed).toBe('true')
      const said = document.getElementById(box?.getAttribute('aria-describedby') ?? '')
      expect(said?.textContent, typed).toContain('A whole number from 0 to 1,000,000')
    }
    type(inputOf('Quantity'), ' 1000000 ')
    await flushPromises()
    expect(inputOf('Quantity')?.getAttribute('aria-invalid')).toBeNull()
    expect(fieldRow('Quantity')?.textContent).not.toContain('A whole number')
    click(preview())
    await settle()
    expect(api.bulkEditThings).toHaveBeenLastCalledWith(
      expect.objectContaining({
        edit: { status: 'owned', set: { quantity: 1000000 } },
        dry_run: true,
      }),
    )
  })
})
