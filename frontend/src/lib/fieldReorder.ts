// A class's fields put in order by their handles: a press on a handle and a
// move (a mouse, a finger or a pen alike: pointer events, the handle takes
// no touch scrolling) carries the field, which takes its place among the
// others as the pointer passes their middles; near the scroller's edge the
// page scrolls along. On a focused handle ↑ and ↓ (or Alt with them) move
// the field one place. The editor saves the order with the class.
import { nextTick, onBeforeUnmount, type Ref, ref } from 'vue'
import { edgeScroll, scrollerOf } from './thingDrag'

type Span = { top: number; bottom: number }

/** Where a row carried from `from` belongs with the pointer at `y`: past
 * each neighbour whose middle it has crossed. `rows` are in their order now. */
function dropIndex(rows: readonly Span[], y: number, from: number): number {
  const middle = (row: Span) => (row.top + row.bottom) / 2
  let to = from
  while (to > 0 && y < middle(rows[to - 1]!)) to -= 1
  while (to < rows.length - 1 && y > middle(rows[to + 1]!)) to += 1
  return to
}

/** `list` with the item at `from` taken out and put at `to`, in place. */
export function moveItem<T>(list: T[], from: number, to: number): void {
  if (from === to || to < 0 || to >= list.length) return
  list.splice(to, 0, ...list.splice(from, 1))
}

const frame: (callback: () => void) => void =
  typeof requestAnimationFrame === 'function'
    ? (callback) => requestAnimationFrame(callback)
    : (callback) => setTimeout(callback, 16)

export function useFieldReorder<T extends { key: string }>(
  list: Ref<T[]>,
  rowsOf: () => HTMLElement[],
  /** Called after each move: the field, where it is now (0-based). */
  moved: (item: T, index: number) => void,
) {
  /** The key of the field being carried. */
  const carried = ref<string | null>(null)
  let pointerY = 0
  let scroller: Element | null = null
  let pointerId: number | null = null

  function follow() {
    const key = carried.value
    if (key === null) return
    const from = list.value.findIndex((item) => item.key === key)
    const rows = rowsOf().map((row) => row.getBoundingClientRect())
    if (from < 0 || rows.length !== list.value.length) return
    const to = dropIndex(rows, pointerY, from)
    if (to !== from) {
      moveItem(list.value, from, to)
      moved(list.value[to]!, to)
    }
  }

  function scrollFrame() {
    if (carried.value === null || !scroller) return
    const box =
      scroller === document.scrollingElement
        ? { top: 0, bottom: window.innerHeight }
        : scroller.getBoundingClientRect()
    const step = edgeScroll(pointerY, box.top, box.bottom)
    if (step) {
      scroller.scrollTop += step
      follow()
    }
    frame(scrollFrame)
  }

  function onMove(event: PointerEvent) {
    if (event.pointerId !== pointerId) return
    pointerY = event.clientY
    follow()
  }

  function onEnd(event: PointerEvent) {
    if (event.pointerId === pointerId) stop()
  }

  // The window hears the pointer: the handle's row moves in the page as the
  // field changes places, and a node moved loses its pointer capture.
  function stop() {
    carried.value = null
    pointerId = null
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onEnd)
    window.removeEventListener('pointercancel', onEnd)
  }

  /** A press on the handle of `item`: the main button, or a finger or a pen. */
  function grab(event: PointerEvent, item: T) {
    if (event.pointerType === 'mouse' && event.button !== 0) return
    // No text selection, and no scroll (with the handle's `touch-action: none`).
    event.preventDefault()
    stop()
    pointerId = event.pointerId
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onEnd)
    window.addEventListener('pointercancel', onEnd)
    carried.value = item.key
    pointerY = event.clientY
    scroller = scrollerOf(event.currentTarget as HTMLElement)
    frame(scrollFrame)
  }

  /** ↑ / ↓ on a focused handle; focus stays on the handle as the row moves. */
  function onKey(event: KeyboardEvent, index: number) {
    const by = event.key === 'ArrowUp' ? -1 : event.key === 'ArrowDown' ? 1 : 0
    if (!by || event.ctrlKey || event.metaKey || event.shiftKey) return
    event.preventDefault()
    const to = index + by
    if (to < 0 || to >= list.value.length) return
    const target = event.currentTarget as HTMLElement
    moveItem(list.value, index, to)
    moved(list.value[to]!, to)
    void nextTick(() => target.focus())
  }

  onBeforeUnmount(stop)
  return { carried, grab, onKey }
}
