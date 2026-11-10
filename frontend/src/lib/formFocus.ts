// A form a card's pencil opens at one field: the field's section comes into
// view and lights for a moment, and the field takes focus.
import { nextTick, ref, watch, type Ref } from 'vue'

export function useFormFocus(
  form: Readonly<Ref<HTMLElement | null>>,
  focus: () => string | null,
  show: Ref<boolean>,
) {
  const flashing = ref<string | null>(null)
  let flashTimer: ReturnType<typeof setTimeout> | undefined

  // Brings the asked-for field's section into view, heading first, and focuses
  // the field, the section lit for a moment. Runs once the form is in and again
  // when the modal has opened, after the dialog's own first focus.
  function focusField() {
    const target = focus()
    const field = target ? form.value?.querySelector<HTMLElement>(`[data-focus="${target}"]`) : null
    if (!target || !field) return
    // A date's box takes focus as Tab gives it: ringed, its picker shut.
    field.querySelector<HTMLElement>('input, textarea, select')?.focus({ preventScroll: true })
    const area = field.closest<HTMLElement>('[data-section]')
    ;(area ?? field).scrollIntoView({ block: 'start' })
    field.scrollIntoView({ block: 'nearest' })
    if (flashing.value === null) {
      flashing.value = area?.dataset.section ?? null
      clearTimeout(flashTimer)
      flashTimer = setTimeout(() => (flashing.value = null), 1600)
    }
  }

  watch(show, (open) => {
    if (!open) flashing.value = null
  })
  // The form may be built a tick after the modal opens, and the dialog takes
  // focus as it opens: the field takes it back right after that.
  watch(form, (element) => {
    if (element && show.value) setTimeout(focusField, 0)
  })

  return { flashing, focusField }
}

/** After a Save the form refused: the first field it marked comes into view,
 * its label and its error with it, and takes focus, so a field out of sight
 * does not leave Save looking dead. */
export async function revealInvalid(root: ParentNode | null | undefined) {
  // The errors render on the next tick of the Save that asked for them.
  await nextTick()
  const field = root?.querySelector<HTMLElement>('.ik-field--invalid')
  if (!field) return
  field.scrollIntoView({ block: 'center', behavior: 'smooth' })
  field
    .querySelector<HTMLElement>('input, textarea, select, button, [tabindex]')
    ?.focus({ preventScroll: true })
}
