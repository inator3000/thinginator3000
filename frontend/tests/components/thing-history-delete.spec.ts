// A history entry is deleted after a confirm: it leaves the list at once, and
// comes back (with an error message) when the server refuses; one already
// gone (deleted from another tab) stays gone without an error.
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'
import { ApiError } from '@inator/ui-kit/api'
import { clearToasts, Toaster, useCursorPager } from '@inator/ui-kit/v2'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ThingEvent } from '../../src/api/contracts'
import { provideEditMode } from '../../src/lib/editMode'

const LAMP = '019f0000-0000-7000-8000-0000000000b1'

function entry(id: string, quantity: number): ThingEvent {
  return {
    id,
    thing_id: LAMP,
    event_type: 'updated',
    payload: { fields: ['quantity'], changes: { quantity: { from: quantity - 1, to: quantity } } },
    created_at: `2026-10-19T10:0${quantity}:00Z`,
    created_by_id: '019f0000-0000-7000-8000-0000000000a1',
  } as ThingEvent
}
const entries = [
  entry('019f0000-0000-7000-8000-0000000000e3', 3),
  entry('019f0000-0000-7000-8000-0000000000e2', 2),
]

const api = vi.hoisted(() => ({ deleteThingEvent: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingHistory from '../../src/components/ThingHistory.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  api.deleteThingEvent.mockReset()
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
  localStorage.clear()
})

async function openHistory(edit?: boolean, items: ThingEvent[] = entries) {
  const Host = defineComponent({
    setup() {
      if (edit !== undefined) provideEditMode(ref(edit))
      const pager = useCursorPager<ThingEvent>({
        fetchPage: async () => ({ items, next_cursor: null, has_more: false }),
      })
      void pager.reset()
      return () => h(ThingHistory, { thingId: LAMP, pager })
    },
  })
  wrapper = mount(() => [h(Host), h(Toaster)], {
    attachTo: document.body,
    global: { stubs: { transition: false } },
  })
  await flushPromises()
  expect(rows()).toHaveLength(2)
}

const rows = () => [...document.body.querySelectorAll('.t-timeline__item')]
const hint = () => document.body.querySelector('.ik-card__header')?.textContent ?? ''
/** The open confirmation's answer that reads `label`. */
const answer = (label: string) =>
  [...(document.body.querySelector('dialog[open]')?.querySelectorAll('button') ?? [])].find(
    (button) => button.textContent?.trim() === label,
  )

async function press(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such control')
  element.click()
  await flushPromises()
}

/** Asks to delete the first entry and confirms in the dialog. */
async function deleteFirst() {
  await press(rows()[0]?.querySelector('[aria-label="Delete entry"]'))
  expect(document.body.textContent).toContain('Delete this history entry?')
  expect(document.body.textContent).toContain("The thing itself won't change.")
  await press(answer('Delete'))
}

describe('deleting a history entry', () => {
  it('removes the row once confirmed and counts one entry less', async () => {
    api.deleteThingEvent.mockResolvedValue(undefined)
    await openHistory()
    expect(hint()).toContain('2 events')

    await deleteFirst()

    expect(api.deleteThingEvent).toHaveBeenCalledWith(LAMP, entries[0].id)
    expect(rows()).toHaveLength(1)
    expect(rows()[0].textContent).toContain('2')
    expect(hint()).toContain('1 event')
  })

  it('keeps the row when the dialog is cancelled', async () => {
    await openHistory()
    await press(rows()[0]?.querySelector('[aria-label="Delete entry"]'))
    await press(answer('Cancel'))

    expect(api.deleteThingEvent).not.toHaveBeenCalled()
    expect(rows()).toHaveLength(2)
  })

  it('puts the row back in its place and says so when the delete fails', async () => {
    let fail: (reason: Error) => void = () => {}
    api.deleteThingEvent.mockImplementation(
      () =>
        new Promise((_resolve, reject) => {
          fail = reject
        }),
    )
    await openHistory()
    const first = rows()[0].textContent

    await deleteFirst()
    // Gone while the request is out…
    expect(rows()).toHaveLength(1)

    fail(new Error('Service unavailable'))
    await flushPromises()
    // …and back, first again, when it fails.
    await vi.waitFor(() => expect(rows()).toHaveLength(2))
    expect(rows()[0].textContent).toBe(first)
    expect(hint()).toContain('2 events')
    await vi.waitFor(() => expect(document.body.textContent).toContain('Service unavailable'))
  })
  it('keeps the row gone, quietly, when the entry was already deleted', async () => {
    api.deleteThingEvent.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 404 }),
        'History entry not found',
        { detail: { code: 'thing.event_not_found' } },
        'DELETE',
      ),
    )
    await openHistory()

    await deleteFirst()

    expect(rows()).toHaveLength(1)
    expect(hint()).toContain('1 event')
    expect(document.body.textContent).not.toContain('not found')
  })
})

describe('where the bin stands', () => {
  // Entries that show outside edit mode too: changes of status.
  const statuses = [
    { ...entries[0], event_type: 'status_changed', payload: { from: 'owned', to: 'gone' } },
    { ...entries[1], event_type: 'status_changed', payload: { from: 'wanted', to: 'owned' } },
  ] as ThingEvent[]
  /** A touch screen: no pointer that hovers. */
  function touchScreen() {
    const real = window.matchMedia.bind(window)
    vi.spyOn(window, 'matchMedia').mockImplementation((query: string) =>
      query.includes('hover')
        ? Object.create(real(query), {
            matches: { value: false },
            addEventListener: { value: () => {} },
            removeEventListener: { value: () => {} },
          })
        : real(query),
    )
  }
  const end = (row: Element | undefined) => row?.querySelector('.t-timeline__end')
  const bin = (row: Element | undefined) => row?.querySelector('[aria-label="Delete entry"]')
  const time = (row: Element | undefined) => row?.querySelector('.t-timeline__when')

  it("with a mouse, shares the time's place at the end of each row", async () => {
    await openHistory(false, statuses)
    for (const row of rows()) {
      // Both in the one cell at the row's end; hover or focus swaps them.
      expect(end(row)?.contains(time(row) ?? null)).toBe(true)
      expect(end(row)?.contains(bin(row) ?? null)).toBe(true)
    }
    // No ⋮ menu beside it.
    expect(document.body.querySelector('.t-timeline [aria-haspopup]')).toBeNull()
  })

  it('on a touch screen, keeps the time outside edit mode, with nothing to delete', async () => {
    touchScreen()
    await openHistory(false, statuses)
    for (const row of rows()) {
      expect(time(row)?.textContent).toBeTruthy()
      expect(bin(row)).toBeNull()
    }
    expect(document.body.querySelector('.t-timeline [aria-haspopup]')).toBeNull()
  })

  it('on a touch screen in edit mode, shows the bin in place of the time', async () => {
    touchScreen()
    api.deleteThingEvent.mockResolvedValue(undefined)
    await openHistory(true, statuses)
    for (const row of rows()) {
      expect(time(row)).toBeNull()
      expect(end(row)?.contains(bin(row) ?? null)).toBe(true)
    }

    await deleteFirst()

    expect(api.deleteThingEvent).toHaveBeenCalledWith(LAMP, statuses[0].id)
  })
})
