// A form a card's pencil opens at one field: the field's section comes into
// view and lights for a moment, the field takes focus; and, until the pointer
// moves, a field resting under it shows no hover border.
import { ref, watch, type Ref } from 'vue'

export function useFormFocus(
  form: Readonly<Ref<HTMLElement | null>>,
  focus: () => string | null,
  show: Ref<boolean>,
) {
  const flashing = ref<string | null>(null)
  let flashTimer: ReturnType<typeof setTimeout> | undefined

  // Brings the asked-for field's section into view, heading first, and focuses
  // the field, the section lit for a moment. Runs once the form is in and again when the modal has opened,
  // after naive's own first-control focus.
  function focusField() {
    const target = focus()
    const field = target ? form.value?.querySelector<HTMLElement>(`[data-focus="${target}"]`) : null
    if (!target || !field) return
    // A date picker's box takes focus as Tab gives it: ringed, its calendar shut.
    field
      .querySelector<HTMLElement>('.n-input[tabindex="0"], input, textarea')
      ?.focus({ preventScroll: true })
    const area = field.closest<HTMLElement>('[data-section]')
    ;(area ?? field).scrollIntoView({ block: 'start' })
    field.scrollIntoView({ block: 'nearest' })
    if (flashing.value === null) {
      flashing.value = area?.dataset.section ?? null
      clearTimeout(flashTimer)
      flashTimer = setTimeout(() => (flashing.value = null), 1600)
    }
  }

  // The modal opens under a resting pointer: whatever field lands there would
  // show naive's hover border, the same colour as focus, next to the field the
  // form focused. Hover shows once the pointer really moves. Temporary, for this
  // form only, until the kit owns it for every modal (ui-kit #109).
  const pointerMoved = ref(false)
  function onPointerMove(event: PointerEvent) {
    if (event.movementX || event.movementY) pointerMoved.value = true
  }

  watch(show, (open) => {
    if (open) pointerMoved.value = false
    else flashing.value = null
  })
  // The modal builds the form a tick after it opens, and naive's focus trap
  // takes focus as it mounts: the field takes it back right after that.
  watch(form, (element) => {
    if (element && show.value) setTimeout(focusField, 0)
  })

  return { flashing, focusField, pointerMoved, onPointerMove }
}
