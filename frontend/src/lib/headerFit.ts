import { nextTick, onBeforeUnmount, type Ref, ref, watch } from 'vue'

const px = (value: string) => Number.parseFloat(value) || 0

/** The room a card header's title row asks for: each part (title, hint) at its whole width. */
function headingWidth(header: HTMLElement): number {
  const row = header.querySelector<HTMLElement>('.ik-card__title-row')
  if (!row) return 0
  const parts = [...row.children] as HTMLElement[]
  const gap = px(getComputedStyle(row).columnGap)
  return (
    parts.reduce((sum, part) => sum + part.scrollWidth, 0) + gap * Math.max(0, parts.length - 1)
  )
}

/**
 * Whether one more control (`extra`, a card's sort pill) fits in a card
 * header's row beside the controls already there (`controls`, the span in its
 * actions) with the title and hint whole: measured on the header itself, so
 * a narrow card on a wide screen wraps too. It stays where it is while
 * nothing is measured; the caller puts it in the header while this is true
 * and on a row of its own under it otherwise, so there is only ever one.
 * `extra` is measured wherever it is, in the header or under it; `changes`
 * is what else changes the widths (the pill's label, the hint).
 */
export function useHeaderFit(
  controls: Readonly<Ref<HTMLElement | null | undefined>>,
  extra: () => HTMLElement | null | undefined,
  changes: () => unknown,
): Readonly<Ref<boolean>> {
  const fits = ref(true)
  let extraWidth = 0
  function measure() {
    const span = controls.value
    const header = span?.closest<HTMLElement>('.ik-card__header')
    const actions = span?.closest<HTMLElement>('.ik-card__actions')
    if (!span || !header || !actions) return
    const pill = extra()
    if (pill) extraWidth = pill.getBoundingClientRect().width
    const style = getComputedStyle(header)
    // The actions reach into the header's padding by their overhang (a negative margin).
    const room =
      header.clientWidth -
      px(style.paddingLeft) -
      px(style.paddingRight) -
      px(getComputedStyle(actions).marginRight)
    const inHeader = !!pill && span.contains(pill)
    const own = span.getBoundingClientRect().width
    const wanted =
      inHeader || !extraWidth ? own : own + px(getComputedStyle(span).columnGap) + extraWidth
    fits.value = Math.ceil(headingWidth(header) + px(style.columnGap) + wanted) <= Math.floor(room)
  }
  const observer =
    typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(() => measure())
  watch(
    controls,
    (span, before) => {
      const header = (el: HTMLElement | null | undefined) =>
        el?.closest<HTMLElement>('.ik-card__header')
      const was = header(before)
      if (was) observer?.unobserve(was)
      const now = header(span)
      if (now) observer?.observe(now)
      measure()
    },
    { flush: 'post' },
  )
  watch(changes, () => void nextTick(measure), { flush: 'post' })
  onBeforeUnmount(() => observer?.disconnect())
  return fits
}
