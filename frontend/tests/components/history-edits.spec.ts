// History's field edits: one row per save, worded by what the value became;
// the first tab, "Important" outside edit mode, leaves the edits (fields,
// photos, documents, classes) out and says how many, "All" in edit mode shows
// them, and Changes shows them in either mode.
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, ref, watch } from 'vue'
import { clearToasts, Toaster, useCursorPager } from '@inator3000/ui-kit/v2'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { HistoryKind, ThingEvent } from '../../src/api/contracts'
import { provideEditMode } from '../../src/lib/editMode'
import { historyRows } from '../../src/lib/history'
import { describeEvent } from '../../src/lib/thingEvents'

const LAMP = '019f0000-0000-7000-8000-0000000000b1'
const SAVE_A = '019f0000-0000-7000-8000-00000000aaaa'
const SAVE_B = '019f0000-0000-7000-8000-00000000bbbb'

let serial = 0
function entry(
  event_type: string,
  payload: Record<string, unknown>,
  save_id: string | null = null,
): ThingEvent {
  serial += 1
  return {
    id: `019f0000-0000-7000-8000-${String(serial).padStart(12, '0')}`,
    thing_id: LAMP,
    event_type,
    payload,
    save_id,
    created_at: `2026-10-19T10:${String(60 - serial).padStart(2, '0')}:00Z`,
    created_by_id: null,
  }
}
const updated = (changes: Record<string, { from: unknown; to: unknown }>, save?: string) =>
  entry('updated', { fields: Object.keys(changes), changes }, save)
const classValues = (changes: { field: string; from: unknown; to: unknown }[], save?: string) =>
  entry('fields_changed', { changes }, save)

beforeEach(() => {
  serial = 0
})

describe('how one field edit reads', () => {
  const line = (from: unknown, to: unknown) =>
    describeEvent(updated({ manufacturer: { from, to } }))

  it('sets, clears and changes a value', () => {
    expect(line(null, 'DELONGHI')).toEqual({
      kind: 'edited',
      title: 'Set manufacturer: DELONGHI',
      meta: '',
    })
    expect(line('DELONGHI', null)).toEqual({
      kind: 'edited',
      title: 'Cleared manufacturer (was DELONGHI)',
      meta: '',
    })
    expect(line('DELONGHI', 'De’Longhi')).toEqual({
      kind: 'edited',
      title: 'Changed manufacturer',
      meta: 'DELONGHI → De’Longhi',
    })
  })

  it('takes an empty text or only spaces for no value', () => {
    expect(line('', 'Bosch').title).toBe('Set manufacturer: Bosch')
    expect(line('  ', 'Bosch').title).toBe('Set manufacturer: Bosch')
    expect(line('Bosch', '').title).toBe('Cleared manufacturer (was Bosch)')
    expect(line('Bosch', ' \t').title).toBe('Cleared manufacturer (was Bosch)')
    expect(line(null, '').title).toBe('Cleared manufacturer')
  })

  it("words a class field's value and a date the same way", () => {
    expect(describeEvent(classValues([{ field: 'Обʼєм', from: null, to: '2 л' }])).title).toBe(
      'Set Обʼєм: 2 л',
    )
    expect(describeEvent(classValues([{ field: 'Mount', from: 'E', to: null }])).title).toBe(
      'Cleared Mount (was E)',
    )
    expect(describeEvent(updated({ warranty_until: { from: '2027-01-01', to: null } })).title).toBe(
      'Cleared warranty (was 1 Jan 2027)',
    )
    expect(describeEvent(updated({ quantity: { from: 1, to: 2 } }))).toMatchObject({
      title: 'Changed quantity',
      meta: '1 → 2',
    })
  })
})

describe('History rows', () => {
  it("makes one row of a save's field edits, its own and its classes'", () => {
    const events = [
      classValues([{ field: 'Mount', from: null, to: 'E' }], SAVE_A),
      entry('status_changed', { from: 'owned', to: 'gone', note: 'Sold' }),
      updated(
        { manufacturer: { from: null, to: 'Sony' }, model: { from: 'A7', to: 'A7 III' } },
        SAVE_A,
      ),
    ]

    const { rows } = historyRows(events, true)

    expect(rows.map((row) => row.title)).toEqual(['Edited 3 fields', 'Marked gone'])
    expect(rows[0]?.ids).toEqual([events[0]?.id, events[2]?.id])
    expect(rows[0]?.meta).toBe('manufacturer, model, Mount')
    // In the order they were written.
    expect(rows[0]?.lines).toEqual([
      { title: 'Set manufacturer: Sony', meta: '' },
      { title: 'Changed model', meta: 'A7 → A7 III' },
      { title: 'Set Mount: E', meta: '' },
    ])
    expect(rows[1]?.note).toBe('Sold')
    // When the save was: its newest entry.
    expect(rows[0]?.at).toBe(events[0]?.created_at)
  })

  it('groups only field edits, whatever else carries a save', () => {
    // An imported export may name a save on any entry.
    const events = [
      updated({ model: { from: null, to: 'X' } }, SAVE_A),
      entry('created', {}, SAVE_A),
    ]

    const { rows } = historyRows(events, true)

    expect(rows.map((row) => row.title)).toEqual(['Set model: X', 'Added'])
  })

  it('keeps separate saves and entries without a save as rows of their own', () => {
    const events = [
      updated({ vendor: { from: null, to: 'Rozetka' } }, SAVE_B),
      updated({ model: { from: null, to: 'X' } }, SAVE_A),
      updated({ serial_number: { from: null, to: 'S1' } }),
      updated({ quantity: { from: 1, to: 2 } }),
    ]

    const { rows } = historyRows(events, true)

    expect(rows.map((row) => row.title)).toEqual([
      'Set shop: Rozetka',
      'Set model: X',
      'Set serial number: S1',
      'Changed quantity',
    ])
    // One field: its own line, nothing to open.
    expect(rows.every((row) => row.lines.length === 0)).toBe(true)
  })

  it('leaves field edits out, counted, and keeps everything else', () => {
    const kept = [
      entry('created', {}),
      entry('moved', { from: null, to: { id: 'p', name: 'Гараж' } }),
      entry('status_changed', { from: 'owned', to: 'gone', note: 'Віддав братові' }),
      entry('maintenance_added', { maintenance: { title: 'Descale' }, done_on: '2026-10-01' }),
      entry('duplicated', { from: { id: 'x', name: 'Lamp' } }),
      entry('child_deleted', { child: { id: 'y', name: 'Bulb' } }),
      entry('imported', {}),
    ]
    const events = [
      updated({ model: { from: null, to: 'X' } }, SAVE_A),
      ...kept.slice(0, 5),
      classValues([{ field: 'Mount', from: null, to: 'E' }], SAVE_A),
      updated({ vendor: { from: null, to: 'Y' } }),
      ...kept.slice(5),
      entry('updated', { fields: ['notes'], changes: {} }),
    ]

    const { rows, hiddenEdits } = historyRows(events, false)

    expect(rows.map((row) => row.id)).toEqual(kept.map((event) => event.id))
    expect(hiddenEdits).toBe(3)
  })

  it('counts what classes a thing is in as edits, all but a class deleted from the workspace', () => {
    const coffee = { id: 'c', name: 'Coffee machine' }
    const classEdits = [
      entry('class_applied', { class: coffee }),
      entry('class_removed', { class: coffee, dropped_values: 2 }),
      entry('builtin_added', { name: 'Purchase', reason: 'values_set' }),
      entry('builtin_removed', { name: 'Warranty', dropped_values: 1 }),
      entry('class_fields_removed', { class: coffee, dropped_values: ['Grinder'] }),
    ]
    // The class itself was deleted, for every thing in the workspace: not
    // something done to this thing, so it stays in view.
    const classDeleted = entry('class_removed', { class: coffee, reason: 'class_deleted' })
    const created = entry('created', {})
    const events = [...classEdits, classDeleted, created]

    const viewing = historyRows(events, false)
    expect(viewing.rows.map((row) => row.id)).toEqual([classDeleted.id, created.id])
    expect(viewing.rows[0]?.meta).toBe('the class was deleted')
    expect(viewing.hiddenEdits).toBe(5)

    const editing = historyRows(events, true)
    expect(editing.rows.map((row) => row.title)).toEqual([
      'Is now a Coffee machine',
      'No longer a Coffee machine',
      'Added Purchase',
      'Removed Warranty',
      'Coffee machine fields removed',
      'No longer a Coffee machine',
      'Added',
    ])
    expect(editing.hiddenEdits).toBe(0)
  })

  it("counts a photo's and a document's entries as edits", () => {
    const files = [
      entry('photo_added', { photo: { id: 'f', name: 'front.jpg' }, cover: true }),
      entry('photo_added', { photo: { id: 'g', name: 'back.jpg' } }),
      entry('cover_changed', { from: null, to: { id: 'g', name: 'back.jpg' } }),
      entry('photo_removed', { photo: { id: 'f', name: 'front.jpg' } }),
      entry('document_added', { document: { id: 'd', name: 'manual.pdf' }, kind: 'manual' }),
      entry('document_updated', { document: { id: 'd', name: 'Manual' } }),
      entry('document_removed', { document: { id: 'd', name: 'Manual' } }),
    ]
    const created = entry('created', {})
    const events = [...files, created]

    // Outside edit mode only the creation shows; the seven are counted like field edits.
    const viewing = historyRows(events, false)
    expect(viewing.rows.map((row) => row.id)).toEqual([created.id])
    expect(viewing.hiddenEdits).toBe(7)

    // In edit mode each is a row of its own, as written.
    const editing = historyRows(events, true)
    expect(editing.rows.map((row) => row.title)).toEqual([
      'Photo added as the cover',
      'Photo added',
      'Cover changed',
      'Photo removed',
      'Manual added',
      'Document changed',
      'Document removed',
      'Added',
    ])
    expect(editing.hiddenEdits).toBe(0)
  })
})

const api = vi.hoisted(() => ({ deleteThingEvent: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingHistory from '../../src/components/ThingHistory.vue'

describe('the History card', () => {
  let wrapper: ReturnType<typeof mount> | undefined

  beforeEach(() => {
    api.deleteThingEvent.mockReset()
    localStorage.clear()
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    clearToasts()
    document.body.innerHTML = ''
    localStorage.clear()
  })

  // The page's edit mode, as the Thing page provides it to its cards.
  const editMode = ref(false)

  async function open(entries: ThingEvent[], edit = true) {
    wrapper?.unmount()
    editMode.value = edit
    const Host = defineComponent({
      setup() {
        provideEditMode(editMode)
        const pager = useCursorPager<ThingEvent>({
          fetchPage: async () => ({ items: entries, next_cursor: null, has_more: false }),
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
  }

  const rows = () => [...document.body.querySelectorAll('.t-timeline__item')]
  const card = () => document.body.textContent ?? ''
  /** The open confirmation's answer that reads `label`. */
  const answer = (label: string) =>
    [...(document.body.querySelector('dialog[open]')?.querySelectorAll('button') ?? [])].find(
      (button) => button.textContent?.trim() === label,
    )
  const hint = () => document.body.querySelector('.ik-card__hint')?.textContent ?? ''
  async function press(element: Element | null | undefined) {
    if (!(element instanceof HTMLElement)) throw new Error('no such control')
    element.click()
    await flushPromises()
  }

  it('hides field edits outside edit mode, says how many when nothing else is left', async () => {
    const entries = [
      updated({ model: { from: null, to: 'X' } }, SAVE_A),
      classValues([{ field: 'Mount', from: null, to: 'E' }], SAVE_A),
      updated({ vendor: { from: null, to: 'Y' } }),
    ]
    await open(entries, false)

    expect(rows()).toHaveLength(0)
    expect(card()).toContain('2 edits hidden')
    expect(hint()).not.toContain('0 events')
    expect(card()).not.toContain('No entries left')
    // No switch of its own: the page's edit mode decides.
    expect(document.body.querySelector('[role="switch"]')).toBeNull()

    editMode.value = true
    await flushPromises()
    expect(rows().map((row) => row.querySelector('.t-timeline__title')?.textContent)).toEqual([
      'Edited 2 fields',
      'Set shop: Y',
    ])
    expect(card()).not.toContain('edits hidden')
    expect(hint()).toContain('2 events')

    editMode.value = false
    await flushPromises()
    expect(rows()).toHaveLength(0)
    expect(card()).toContain('2 edits hidden')
  })

  it('counts the hidden edits next to the entries shown', async () => {
    await open(
      [
        updated({ model: { from: null, to: 'X' } }, SAVE_A),
        entry('created', {}),
        updated({ vendor: { from: null, to: 'Y' } }),
      ],
      false,
    )

    expect(rows()).toHaveLength(1)
    expect(hint()).toBe('1 event · 2 hidden')
  })

  it("opens a save's row to its lines", async () => {
    await open([
      updated(
        { manufacturer: { from: 'DELONGHI', to: null }, model: { from: null, to: 'ECAM' } },
        SAVE_A,
      ),
    ])
    const toggle = rows()[0]?.querySelector('button[aria-expanded]')
    expect(toggle?.getAttribute('aria-expanded')).toBe('false')
    expect(card()).not.toContain('Set model: ECAM')

    await press(toggle)

    expect(toggle?.getAttribute('aria-expanded')).toBe('true')
    const lines = [...(rows()[0]?.querySelectorAll('.t-timeline__lines li') ?? [])]
    expect(lines.map((item) => item.textContent?.trim())).toEqual([
      'Cleared manufacturer (was DELONGHI)',
      'Set model: ECAM',
    ])

    await press(toggle)
    expect(toggle?.getAttribute('aria-expanded')).toBe('false')
    expect(card()).not.toContain('Set model: ECAM')
  })

  it("deletes a save's row with one request", async () => {
    const entries = [
      classValues([{ field: 'Mount', from: null, to: 'E' }], SAVE_A),
      updated({ model: { from: null, to: 'X' } }, SAVE_A),
      entry('created', {}),
    ]
    api.deleteThingEvent.mockResolvedValue(undefined)
    await open(entries)

    await press(rows()[0]?.querySelector('[aria-label="Delete entry"]'))
    await press(answer('Delete'))

    // The server takes the rest of the save with it.
    expect(api.deleteThingEvent.mock.calls).toEqual([[LAMP, entries[0]?.id]])
    expect(rows()).toHaveLength(1)
    expect(card()).not.toContain('could not be deleted')
  })

  it("brings a save's row back whole when the delete fails", async () => {
    const entries = [
      classValues([{ field: 'Mount', from: null, to: 'E' }], SAVE_A),
      updated({ model: { from: null, to: 'X' } }, SAVE_A),
    ]
    api.deleteThingEvent.mockRejectedValue(new Error('Service unavailable'))
    await open(entries)

    await press(rows()[0]?.querySelector('[aria-label="Delete entry"]'))
    await press(answer('Delete'))

    await vi.waitFor(() => expect(card()).toContain('Service unavailable'))
    expect(rows()).toHaveLength(1)
    expect(rows()[0]?.querySelector('.t-timeline__title')?.textContent).toBe('Edited 2 fields')
  })

  // The card as the Thing page holds it: the filter is the page's, and the
  // server answers each tab's pages (Changes leaves the maintenance out).
  const fetched: string[] = []
  // Pages that fail once, as `kind:page`.
  const failing = new Set<string>()
  async function openFeed(pages: Record<HistoryKind, ThingEvent[][]>, edit: boolean) {
    wrapper?.unmount()
    fetched.length = 0
    editMode.value = edit
    const Host = defineComponent({
      setup() {
        provideEditMode(editMode)
        const kind = ref<HistoryKind>('all')
        const pager = useCursorPager<ThingEvent>({
          fetchPage: async (cursor) => {
            const at = cursor ? Number(cursor) : 0
            fetched.push(`${kind.value}:${at}`)
            if (failing.delete(`${kind.value}:${at}`)) throw new Error('Service unavailable')
            const list = pages[kind.value]
            const more = at + 1 < list.length
            return {
              items: list[at] ?? [],
              next_cursor: more ? String(at + 1) : null,
              has_more: more,
            }
          },
        })
        watch(kind, () => {
          pager.clear()
          void pager.reset()
        })
        void pager.reset()
        return () =>
          h(ThingHistory, {
            thingId: LAMP,
            pager,
            kind: kind.value,
            'onUpdate:kind': (next: HistoryKind) => {
              kind.value = next
            },
          })
      },
    })
    wrapper = mount(() => [h(Host), h(Toaster)], {
      attachTo: document.body,
      global: { stubs: { transition: false } },
    })
    await flushPromises()
  }
  const tabs = () => [...document.body.querySelectorAll<HTMLElement>('[role="tab"]')]
  const tabNames = () => tabs().map((tab) => tab.textContent?.trim())
  const selected = () => tabs().find((tab) => tab.getAttribute('aria-selected') === 'true')
  const titles = () => rows().map((row) => row.querySelector('.t-timeline__title')?.textContent)

  it('names the first tab Important outside edit mode and All in it, the same tab either way', async () => {
    const all = [updated({ model: { from: null, to: 'X' } }), entry('created', {})]
    await openFeed({ all: [all], maintenance: [[]], changes: [all] }, false)

    expect(tabNames()).toEqual(['Important', 'Maintenance', 'Changes'])
    expect(selected()?.textContent?.trim()).toBe('Important')
    expect(document.body.querySelector('[role="tabpanel"]')?.getAttribute('aria-label')).toBe(
      'History: Important',
    )
    expect(titles()).toEqual(['Added'])

    editMode.value = true
    await flushPromises()
    expect(tabNames()).toEqual(['All', 'Maintenance', 'Changes'])
    expect(selected()?.textContent?.trim()).toBe('All')
    expect(titles()).toEqual(['Set model: X', 'Added'])
    // Still the tab it was: nothing is asked for again.
    expect(fetched).toEqual(['all:0'])

    editMode.value = false
    await flushPromises()
    expect(selected()?.textContent?.trim()).toBe('Important')
    expect(titles()).toEqual(['Added'])
  })

  it("hides a photo's and a document's entries from Important, counted with the field edits", async () => {
    const all = [
      entry('photo_added', { photo: { id: 'f', name: 'front.jpg' } }),
      entry('photo_removed', { photo: { id: 'f', name: 'front.jpg' } }),
      entry('document_added', { document: { id: 'd', name: 'manual.pdf' }, kind: 'manual' }),
      updated({ model: { from: null, to: 'X' } }),
      entry('created', {}),
    ]
    await openFeed({ all: [all], maintenance: [[]], changes: [all] }, false)

    expect(titles()).toEqual(['Added'])
    expect(hint()).toBe('1 event · 4 hidden')
  })

  it('shows every change under Changes outside edit mode, hiding none, without the bins', async () => {
    const changes = [
      entry('photo_added', { photo: { id: 'f', name: 'front.jpg' } }),
      updated({ model: { from: null, to: 'X' } }),
      entry('created', {}),
    ]
    await openFeed({ all: [changes], maintenance: [[]], changes: [changes] }, false)
    await press(tabs()[2])

    expect(fetched).toEqual(['all:0', 'changes:0'])
    expect(titles()).toEqual(['Photo added', 'Set model: X', 'Added'])
    expect(hint()).toBe('3 events')
    expect(card()).not.toContain('hidden')
    // A history entry is deleted in edit mode only.
    expect(document.body.querySelector('[aria-label="Delete entry"]')).toBeNull()

    await press(tabs()[0])
    expect(titles()).toEqual(['Added'])
    expect(hint()).toBe('1 event · 2 hidden')
  })

  it('says the edits are under Changes when Important has nothing else', async () => {
    const edits = [updated({ model: { from: null, to: 'X' } })]
    await openFeed({ all: [edits], maintenance: [[]], changes: [edits] }, false)

    expect(rows()).toHaveLength(0)
    expect(card()).toContain('1 edit hidden. Changes shows it.')
  })

  const button = (label: string) =>
    [...document.body.querySelectorAll('button')].find((node) => node.textContent?.trim() === label)
  const edits = (count: number) =>
    Array.from({ length: count }, (_, at) => updated({ model: { from: null, to: `V${at}` } }))

  it('reads on past a page of only edits when asked, not the whole history at once', async () => {
    const first = edits(4)
    const second = [entry('moved', { to: null }), ...edits(2)]
    await openFeed({ all: [first, second, edits(3)], maintenance: [[]], changes: [first] }, false)

    // What is hidden so far, and the way on: not an empty card, nor "No entries left".
    expect(rows()).toHaveLength(0)
    expect(card()).toContain('4 edits hidden. Changes shows them.')
    expect(card()).not.toContain('No entries left')
    expect(button('Show all history')).toBeUndefined()

    await press(button('Load more'))
    expect(fetched).toEqual(['all:0', 'all:1'])
    expect(titles()).toEqual(['Moved to the top level'])

    await press(button('Load more'))
    expect(fetched).toEqual(['all:0', 'all:1', 'all:2'])
    expect(button('Load more')).toBeUndefined()
    expect(hint()).toBe('1 event · 9 hidden')
  })

  it('says why the next page failed, and tries it again', async () => {
    failing.add('all:1')
    await openFeed(
      { all: [edits(2), [entry('created', {})]], maintenance: [[]], changes: [[]] },
      false,
    )

    await press(button('Load more'))
    expect(card()).toContain('Service unavailable')

    await press(button('Try again'))
    expect(titles()).toEqual(['Added'])
    expect(card()).not.toContain('Service unavailable')
  })

  it('reads no further than the first page in edit mode', async () => {
    const edits = Array.from({ length: 6 }, (_, at) =>
      updated({ model: { from: null, to: `V${at}` } }),
    )
    await openFeed(
      { all: [edits, [entry('created', {})]], maintenance: [[]], changes: [edits] },
      true,
    )

    expect(rows()).toHaveLength(5)
    expect(fetched).toEqual(['all:0'])
    expect(card()).toContain('Show all history')
  })
})
