// The Delete dialog: what it sends for the things a deleted Thing holds. The
// default keeps them (moved up to the parent); "Delete them too" deletes the
// subtree; a Thing without children sends no policy at all. Reopening starts
// over: the last pick and the last failure do not carry into the next ask.
import { ApiError } from '@inator/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const api = vi.hoisted(() => ({
  deleteThing: vi.fn(),
  getThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DeleteThingModal from '../../src/components/DeleteThingModal.vue'

const BOX = '019f0000-0000-7000-8000-0000000000b0'
const box = {
  id: BOX,
  parent_id: null,
  name: 'Коробка',
  asset_id: null,
  asset_label: null,
  is_place: true,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  vendor: null,
  warranty_until: null,
  tags: [],
  notes: null,
  path: [{ id: '019f0000-0000-7000-8000-0000000000a0', name: 'Shelf' }],
  children_count: 2,
  descendants_count: 3,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  applied_classes: [],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: true,
  slot: null,
  cover: null,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

let wrapper: ReturnType<typeof mount> | undefined
const show = ref(true)
const deleted = vi.fn()

beforeEach(() => {
  show.value = true
  api.deleteThing.mockResolvedValue(undefined)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

function open(thing: typeof box) {
  const Host = defineComponent({
    setup: () => () =>
      h(DeleteThingModal, {
        thing,
        show: show.value,
        'onUpdate:show': (value: boolean) => {
          show.value = value
        },
        onDeleted: deleted,
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  return flushPromises()
}

function choice(label: string): HTMLInputElement {
  const radio = [...document.body.querySelectorAll<HTMLElement>('.ik-radio')].find((node) =>
    node.textContent?.includes(label),
  )
  const input = radio?.querySelector('input')
  if (!input) throw new Error(`no "${label}" choice`)
  return input
}

async function pressDelete() {
  const button = [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === 'Delete',
  )
  if (!button) throw new Error('no Delete button')
  button.click()
  await flushPromises()
}

describe('the Delete dialog', () => {
  it('keeps the things it holds by default: they move up to the parent', async () => {
    await open(box)
    expect(choice('Move them to Shelf').checked).toBe(true)
    expect(choice('Delete them too').checked).toBe(false)
    await pressDelete()
    expect(api.deleteThing).toHaveBeenCalledWith(BOX, 'move_to_parent')
    expect(deleted).toHaveBeenCalledTimes(1)
    expect(show.value).toBe(false)
  })

  it('sends delete_subtree once "Delete them too" is picked, with the count it showed', async () => {
    await open(box)
    const subtree = choice('Delete them too')
    subtree.checked = true
    subtree.dispatchEvent(new Event('change', { bubbles: true }))
    await flushPromises()
    await pressDelete()
    // "It holds 3 things": a subtree that holds another number by then is refused.
    expect(api.deleteThing).toHaveBeenCalledWith(BOX, 'delete_subtree', 3)
  })

  it('after a refusal for a count that changed, says the new one and sends it next', async () => {
    api.deleteThing.mockRejectedValueOnce(
      new ApiError(
        new Response(null, { status: 409 }),
        'What it holds changed',
        { detail: { code: 'thing.subtree_changed', message: 'What it holds changed' } },
        'DELETE',
      ),
    )
    api.getThing.mockResolvedValue({ ...box, children_count: 3, descendants_count: 5 })
    await open(box)
    const subtree = choice('Delete them too')
    subtree.checked = true
    subtree.dispatchEvent(new Event('change', { bubbles: true }))
    await flushPromises()

    await pressDelete()
    expect(deleted).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('It holds 5 things')

    await pressDelete()
    expect(api.deleteThing).toHaveBeenLastCalledWith(BOX, 'delete_subtree', 5)
    expect(deleted).toHaveBeenCalledTimes(1)
  })

  it('a Thing without children sends no policy, and offers no choice', async () => {
    await open({ ...box, children_count: 0, descendants_count: 0 })
    expect(document.body.querySelector('.ik-radio')).toBeNull()
    await pressDelete()
    expect(api.deleteThing).toHaveBeenCalledWith(BOX, undefined)
  })

  it('reopening forgets the last pick and the last failure', async () => {
    api.deleteThing.mockRejectedValueOnce(new Error('offline'))
    await open(box)
    const subtree = choice('Delete them too')
    subtree.checked = true
    subtree.dispatchEvent(new Event('change', { bubbles: true }))
    await flushPromises()
    await pressDelete()
    expect(document.body.querySelector('[role="alert"]')?.textContent).toContain('offline')

    show.value = false
    await flushPromises()
    show.value = true
    await flushPromises()

    expect(choice('Move them to Shelf').checked).toBe(true)
    expect(choice('Delete them too').checked).toBe(false)
    expect(document.body.querySelector('[role="alert"]')).toBeNull()
    await pressDelete()
    expect(api.deleteThing).toHaveBeenLastCalledWith(BOX, 'move_to_parent')
  })

  it('a failure stays in the dialog with its words, nothing deleted', async () => {
    api.deleteThing.mockRejectedValueOnce(new Error('offline'))
    await open(box)
    await pressDelete()
    expect(deleted).not.toHaveBeenCalled()
    expect(show.value).toBe(true)
    // The failure is announced: the notice is the dialog's one alert, with the error's words.
    const notice = document.body.querySelector('[role="alert"]')
    expect(notice?.textContent).toContain('offline')
  })
})
