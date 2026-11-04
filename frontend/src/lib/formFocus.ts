// A form a card's pencil opens at one field: the field's section comes into
// view and lights for a moment, and the field takes focus.
import { ref, watch, type Ref } from 'vue'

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
