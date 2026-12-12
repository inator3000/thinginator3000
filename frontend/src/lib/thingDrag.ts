// A Thing dragged about the page with a mouse: from Inside into a slot, from
// a slot back to Inside, or from one slot to another. The page keeps what is
// in flight; a slot or the Inside card asks whether it can take it. A touch
// screen has no drag: the fill sheet lists what is inside instead.
import { setLiftedDragImage } from '@inator3000/ui-kit/v2'
import { inject, type InjectionKey, provide, type Ref, ref } from 'vue'
import type { ThingSummary } from '../api/contracts'

/** The drag's own type: file drop zones leave it alone, as they do any in-page drag. */
export const THING_DRAG_TYPE = 'application/x-thinginator-thing'

export type DraggedThing = {
  id: string
  name: string
  /** The slot it is in now, if any. */
  slotFieldId: string | null
  /** Of several, one goes into a slot it is dropped on. */
  quantity: number
  classIds: string[]
}

export type ThingDrag = {
  /** What is being dragged, while it is. */
  dragging: Ref<DraggedThing | null>
  /** `image` is what the pointer carries: the row or tile, lifted as the
   * kit's reorder lifts an item (the browser's own picture of a tile is
   * the link's address, or the photo under the pointer). */
  start: (event: DragEvent, thing: ThingSummary, image?: Element | null) => void
  end: () => void
}

const KEY: InjectionKey<ThingDrag> = Symbol('thing-drag')

/** How far from a scroller's edge a drag starts it moving. */
export const SCROLL_EDGE = 72
/** The most it moves per frame, right at the edge. */
export const SCROLL_STEP = 12

/** The scroll a drag at `y` asks of a scroller spanning `top`..`bottom`:
 * nothing in the middle, more the nearer the edge. The wheel does nothing
 * during a native drag, so the edge is the only way to reach a slot off
 * screen. */
export function edgeScroll(y: number, top: number, bottom: number): number {
  if (y < top + SCROLL_EDGE)
    return -Math.ceil(((top + SCROLL_EDGE - y) / SCROLL_EDGE) * SCROLL_STEP)
  if (y > bottom - SCROLL_EDGE)
    return Math.ceil(((y - (bottom - SCROLL_EDGE)) / SCROLL_EDGE) * SCROLL_STEP)
  return 0
}

/** The element that scrolls the page around `from`: the nearest ancestor
 * that overflows and may scroll (the app shell's content pane), else the
 * document. */
function scrollerOf(from: Element | null): Element | null {
  for (let el = from; el; el = el.parentElement) {
    const overflow = getComputedStyle(el).overflowY
    if ((overflow === 'auto' || overflow === 'scroll') && el.scrollHeight > el.clientHeight)
      return el
  }
  return document.scrollingElement
}

const frame: (callback: () => void) => void =
  typeof requestAnimationFrame === 'function'
    ? (callback) => requestAnimationFrame(callback)
    : (callback) => setTimeout(callback, 16)

/** The page's drag state, for its cards. */
export function provideThingDrag(): ThingDrag {
  const dragging = ref<DraggedThing | null>(null)
  let scroller: Element | null = null
  // Where the pointer is, from the drag's own dragover on the page (any
  // target, taken or not); a frame loop moves the scroller while it is near
  // an edge, at a pace of its own: the browser's dragover comes seldom while
  // the pointer holds still.
  let pointerY: number | null = null
  function onDragover(event: DragEvent) {
    pointerY = event.clientY
  }
  function scrollFrame() {
    if (!scroller) return
    if (pointerY !== null) {
      const bounds =
        scroller === document.scrollingElement
          ? { top: 0, bottom: window.innerHeight }
          : scroller.getBoundingClientRect()
      const delta = edgeScroll(pointerY, bounds.top, bounds.bottom)
      if (delta) scroller.scrollTop += delta
    }
    frame(scrollFrame)
  }
  const drag: ThingDrag = {
    dragging,
    start(event, thing, image) {
      // The data is for a drop outside the page (nothing reads it there);
      // the page's cards read `dragging`, which a dragover can see.
      event.dataTransfer?.setData(THING_DRAG_TYPE, thing.id)
      if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
      // Held where it was taken, raised with the kit's shadow.
      if (image) setLiftedDragImage(event, image)
      dragging.value = {
        id: thing.id,
        name: thing.name,
        slotFieldId: thing.slot_field_id,
        quantity: thing.quantity,
        classIds: thing.classes.map((cls) => cls.id),
      }
      scroller = scrollerOf(event.target as Element | null)
      pointerY = null
      document.addEventListener('dragover', onDragover)
      frame(scrollFrame)
    },
    end() {
      dragging.value = null
      scroller = null
      pointerY = null
      document.removeEventListener('dragover', onDragover)
    },
  }
  provide(KEY, drag)
  return drag
}

/** The page's drag state; none in a card mounted on its own. */
export function useThingDrag(): ThingDrag | null {
  return inject(KEY, null)
}

/** The attributes of a drop target: `takes` says whether the dragged Thing
 * can go here; `onOver` hears when one that can comes over it and leaves;
 * `onDrop` gets it. The target may be several elements (a slot's rows):
 * `zone` names them, so a move between them is no leave. */
export function dropZone(
  drag: ThingDrag | null,
  options: {
    zone: string
    takes: (dragged: DraggedThing) => boolean
    onOver: (over: boolean) => void
    onDrop: (dragged: DraggedThing) => void
  },
) {
  const current = () => {
    const dragged = drag?.dragging.value ?? null
    return dragged && options.takes(dragged) ? dragged : null
  }
  function onDragover(event: DragEvent) {
    const dragged = current()
    if (!dragged) return
    event.preventDefault()
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
    options.onOver(true)
  }
  function onDragleave(event: DragEvent) {
    const to = event.relatedTarget as Element | null
    if (to?.closest?.(`[data-drop-zone="${options.zone}"]`)) return
    options.onOver(false)
  }
  function onDrop(event: DragEvent) {
    options.onOver(false)
    const dragged = current()
    if (!dragged) return
    event.preventDefault()
    drag?.end()
    options.onDrop(dragged)
  }
  return {
    'data-drop-zone': options.zone,
    onDragenter: onDragover,
    onDragover,
    onDragleave,
    onDrop,
  }
}
