// History with a mouse: an entry's bin has its own place after its time and
// shows when the pointer is over the row; nothing lies over it, so the
// pointer anywhere on it is the button's and a click there asks to delete. Reached with the keyboard, the row keyboard focus
// is in shows its bin: on the entry's own toggle the bin comes up as the next
// stop, and on the bin itself it is ringed by the kit's focus ring. Tab goes
// through a row (its toggle, then its bin) before the next row. A row the
// pointer happens to rest on does not show a second bin beside the focused
// one. Read off what Chromium paints: opacity and the outline.
import '@inator/ui-kit/style/core.css'
import '../../src/styles/tailwind.css'
import { mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { userEvent } from 'vitest/browser'
import ThingTimeline from '../../src/components/ThingTimeline.vue'
import { transitionsEnded } from './transitions'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const events = [
  {
    id: 'e1',
    kind: 'edited' as const,
    title: 'Edited 2 fields',
    meta: 'quantity, shop',
    when: '12 Nov 2026',
    lines: [{ title: 'Quantity', meta: '1 → 2' }],
  },
  { id: 'e2', kind: 'moved' as const, title: 'Moved to Office', meta: '', when: '1 Nov 2026' },
  { id: 'e3', kind: 'created' as const, title: 'Added', meta: '', when: '20 Oct 2025' },
]

const rows = () => [...document.querySelectorAll<HTMLElement>('.t-timeline__item')]
const bin = (row: number) => rows()[row].querySelector<HTMLElement>('.t-timeline__action')!
const time = (row: number) => rows()[row].querySelector<HTMLElement>('.t-timeline__when')!
const shown = (element: HTMLElement) => Number(getComputedStyle(element).opacity) > 0.9
/**
 * Waits out the bin's fade, to its end: on a busy machine a fixed 200ms
 * came before the fade had run.
 */
const settle = transitionsEnded

async function mountTimeline() {
  // Something focusable before the list, where Tab starts from.
  const start = document.createElement('button')
  start.textContent = 'before'
  document.body.append(start)
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingTimeline, { props: { events, deletable: true }, attachTo: host })
  start.focus()
  expect(matchMedia('(hover: hover)').matches).toBe(true)
}

it('shows the bin that keyboard focus lands on, ringed, and no other', async () => {
  await mountTimeline()

  await userEvent.tab()
  expect(document.activeElement?.textContent).toContain('Edited 2 fields')
  await settle()
  // Focus in the row: its bin is in sight, the next stop after the toggle.
  expect(shown(bin(0))).toBe(true)
  expect(shown(time(0))).toBe(true)
  expect([1, 2].map((row) => shown(bin(row)))).toEqual([false, false])

  await userEvent.tab()
  const focused = document.activeElement as HTMLElement
  expect(focused.getAttribute('aria-label')).toBe('Delete entry')
  expect(bin(0).contains(focused)).toBe(true)
  await settle()
  expect(shown(bin(0))).toBe(true)
  expect(shown(time(0))).toBe(true)
  // The kit's focus ring, drawn round the bin now in sight.
  const ring = getComputedStyle(focused)
  expect(ring.outlineStyle).toBe('solid')
  expect(Number.parseFloat(ring.outlineWidth)).toBeGreaterThanOrEqual(2)

  await userEvent.tab()
  expect(bin(1).contains(document.activeElement)).toBe(true)
  await settle()
  expect([0, 1, 2].map((row) => shown(bin(row)))).toEqual([false, true, false])
})

it('shows only the focused bin while the pointer rests on another row', async () => {
  await mountTimeline()
  await userEvent.hover(rows()[2])
  await settle()
  expect(shown(bin(2))).toBe(true)

  await userEvent.tab()
  await settle()
  // On the first row's toggle: that row's bin, not the hovered one's.
  expect([0, 1, 2].map((row) => shown(bin(row)))).toEqual([true, false, false])
  await userEvent.tab()
  expect(bin(0).contains(document.activeElement)).toBe(true)
  await settle()
  expect([0, 1, 2].map((row) => shown(bin(row)))).toEqual([true, false, false])
  expect(shown(time(2))).toBe(true)
})

it('hides the bin again once focus leaves the row by mouse', async () => {
  await mountTimeline()
  await userEvent.tab()
  await settle()
  expect(shown(bin(0))).toBe(true)
  // A click elsewhere: no keyboard focus in the row, no pointer over it.
  ;(document.activeElement as HTMLElement).blur()
  await settle()
  expect(shown(bin(0))).toBe(false)
  expect(shown(time(0))).toBe(true)
})

it('is the bin all over, nothing over its middle: the pointer and a click there are its', async () => {
  await mountTimeline()
  // In a card's inset, as on the page: the bin's frame stands 6px past the list's edge.
  document.querySelector<HTMLElement>('.t-timeline')!.parentElement!.style.padding = '0 24px'
  await userEvent.hover(rows()[0])
  await settle()
  expect(shown(bin(0))).toBe(true)
  const button = bin(0).querySelector<HTMLElement>('button')!
  const box = button.getBoundingClientRect()
  // Its middle, and in from each side of the round button.
  const [midX, midY] = [box.left + box.width / 2, box.top + box.height / 2]
  const points = [
    [midX, midY],
    [box.left + 5, midY],
    [box.right - 5, midY],
    [midX, box.top + 5],
    [midX, box.bottom - 5],
  ] as const
  for (const [x, y] of points) {
    const hit = document.elementFromPoint(x, y)
    expect(hit && button.contains(hit), `${x},${y}: ${hit?.className}`).toBe(true)
    expect(getComputedStyle(hit!).cursor).toBe('pointer')
  }
  // A click lands on what is at the bin's centre.
  const centre = document.elementFromPoint(points[0][0], points[0][1]) as HTMLElement
  centre.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
  expect(wrapper!.emitted('delete')).toEqual([['e1']])
  // The time stays in sight beside the bin, never under it.
  expect(shown(time(0))).toBe(true)
  expect(time(0).getBoundingClientRect().right).toBeLessThanOrEqual(box.left + 0.5)
})
