// History's Important tab (outside edit mode) leaves the edits out, so a page
// of the history may add few rows or none. As the card's end comes into view
// the next page is read on its own; a page that adds no row stops the reading
// on "Load more" rather than walking the whole history. Measured in Chromium,
// where the page's own scrolling decides when the next page is asked for.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { useCursorPager } from '@inator3000/ui-kit/v2'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import type { ThingEvent } from '../../src/api/contracts'
import { provideEditMode } from '../../src/lib/editMode'
import ThingHistory from '../../src/components/ThingHistory.vue'

const THING = '019f0000-0000-7000-8000-0000000000b1'

let serial = 0
function entry(event_type: string, payload: Record<string, unknown>): ThingEvent {
  serial += 1
  return {
    id: `019f0000-0000-7000-8000-${String(serial).padStart(12, '0')}`,
    thing_id: THING,
    event_type,
    payload,
    save_id: null,
    created_by_id: null,
    created_at: new Date(Date.UTC(2026, 10, 20, 12, 0) - serial * 60_000).toISOString(),
    linkable_thing_ids: [],
    maintenance: null,
  }
}
const edits = (count: number) =>
  Array.from({ length: count }, (_, at) =>
    entry('updated', { fields: ['model'], changes: { model: { from: null, to: `V${at}` } } }),
  )

let wrapper: ReturnType<typeof mount> | undefined
const fetched: number[] = []

beforeEach(() => {
  setActivePinia(createPinia())
  serial = 0
  fetched.length = 0
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(pages: ThingEvent[][], wait: (page: number) => Promise<void> = async () => {}) {
  const Host = defineComponent({
    setup() {
      provideEditMode(ref(false))
      const pager = useCursorPager<ThingEvent>({
        fetchPage: async (cursor) => {
          const at = cursor ? Number(cursor) : 0
          fetched.push(at)
          await wait(at)
          const more = at + 1 < pages.length
          return {
            items: pages[at] ?? [],
            next_cursor: more ? String(at + 1) : null,
            has_more: more,
          }
        },
      })
      void pager.reset()
      return () =>
        h('div', { style: { width: '340px' } }, [h(ThingHistory, { thingId: THING, pager })])
    },
  })
  wrapper = mount(Host, { attachTo: document.body })
  await flushPromises()
}

const titles = () =>
  [...document.querySelectorAll('.t-timeline__title')].map((node) => node.textContent?.trim())
const loadMore = () =>
  [...document.querySelectorAll<HTMLElement>('button')].find(
    (node) => node.textContent?.trim() === 'Load more',
  )
const visible = (node: HTMLElement | undefined) =>
  !!node && node.getBoundingClientRect().height > 0 && getComputedStyle(node).opacity !== '0'

describe("History's Important tab, page by page", () => {
  it('reads on while pages add rows, and stops on Load more after one that adds none', async () => {
    const moved = entry('moved', { to: null })
    await open([edits(4), [moved, ...edits(2)], edits(3), edits(3), [entry('created', {})]])

    // The first page's edits only: the second is read on its own, and adds
    // the move; the third adds nothing, so the reading stops there.
    await vi.waitFor(() => expect(fetched).toEqual([0, 1, 2]))
    await vi.waitFor(() => expect(visible(loadMore())).toBe(true))
    expect(titles()).toEqual(['Moved to the top level'])
    await new Promise((done) => setTimeout(done, 300))
    expect(fetched).toEqual([0, 1, 2])

    // Asked by hand, it goes on: another page of edits, then the creation.
    loadMore()?.click()
    await vi.waitFor(() => expect(fetched).toEqual([0, 1, 2, 3]))
    await vi.waitFor(() => expect(visible(loadMore())).toBe(true))
    loadMore()?.click()
    await vi.waitFor(() => expect(titles()).toEqual(['Moved to the top level', 'Added']))
    expect(loadMore()).toBeUndefined()
    expect(document.querySelector('.ik-card__hint')?.textContent).toBe('2 events · 12 hidden')
  })

  it('keeps saying what is hidden while the next page loads, with one loading line', async () => {
    let release = () => {}
    const held = new Promise<void>((done) => {
      release = done
    })
    await open([edits(4), [entry('created', {})]], (page) =>
      page === 1 ? held : Promise.resolve(),
    )

    await vi.waitFor(() => expect(fetched).toEqual([0, 1]))
    const card = document.querySelector('.ik-card') as HTMLElement
    await vi.waitFor(() =>
      expect(card.querySelectorAll('.ik-loading, .ik-auto-load__loading')).toHaveLength(1),
    )
    expect(card.textContent).toContain('4 edits hidden. Changes shows them.')

    release()
    await vi.waitFor(() => expect(titles()).toEqual(['Added']))
    expect(card.querySelectorAll('.ik-loading, .ik-auto-load__loading')).toHaveLength(0)
  })
})
