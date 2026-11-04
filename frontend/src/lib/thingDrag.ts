// A Thing dragged about the page with a mouse: from Inside into a slot, from
// a slot back to Inside, or from one slot to another. The page keeps what is
// in flight; a slot or the Inside card asks whether it can take it. A touch
// screen has no drag: the fill sheet lists what is inside instead.
import { inject, type InjectionKey, provide, type Ref, ref } from 'vue'
import type { ThingSummary } from '../api/contracts'

/** The drag's own type: file drop zones leave it alone, as they do any in-page drag. */
export const THING_DRAG_TYPE = 'application/x-thinginator-thing'

export type DraggedThing = {
  id: string
  name: string
  /** The slot it is in now, if any. */
  slotFieldId: string | null
  classIds: string[]
}

export type ThingDrag = {
  /** What is being dragged, while it is. */
  dragging: Ref<DraggedThing | null>
  start: (event: DragEvent, thing: ThingSummary) => void
  end: () => void
}

const KEY: InjectionKey<ThingDrag> = Symbol('thing-drag')

/** The page's drag state, for its cards. */
export function provideThingDrag(): ThingDrag {
  const dragging = ref<DraggedThing | null>(null)
  const drag: ThingDrag = {
    dragging,
    start(event, thing) {
      // The data is for a drop outside the page (nothing reads it there);
      // the page's cards read `dragging`, which a dragover can see.
      event.dataTransfer?.setData(THING_DRAG_TYPE, thing.id)
      if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
      dragging.value = {
        id: thing.id,
        name: thing.name,
        slotFieldId: thing.slot_field_id,
        classIds: thing.classes.map((cls) => cls.id),
      }
    },
    end() {
      dragging.value = null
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
