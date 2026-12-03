import { nextTick, onBeforeUnmount, type Ref, ref, watch } from 'vue'

const px = (value: string) => Number.parseFloat(value) || 0

/** The room a card header's heading asks for: its icon, if any, and each part of the title row (title, hint) at its whole width. */
function headingWidth(header: HTMLElement): number {
  const row = header.querySelector<HTMLElement>('.ik-card__title-row')
  if (!row) return 0
  const parts = [...row.children] as HTMLElement[]
  const gap = px(getComputedStyle(row).columnGap)
  const icon = header.querySelector<HTMLElement>('.ik-card__icon')
  const heading = icon?.parentElement
  const iconWidth =
    icon && heading
      ? icon.getBoundingClientRect().width + px(getComputedStyle(heading).columnGap)
      : 0
  return (
    iconWidth +
    parts.reduce((sum, part) => sum + part.scrollWidth, 0) +
    gap * Math.max(0, parts.length - 1)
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
 * is what else changes the widths (the pill's label, the hint). It fits by
 * what it shows, so a longer label can move it under the header.
 * `extra` may be several controls that move together (a class card's sort
 * and switch): they take their widths and the span's gap between them, so a
 * row under the header that spreads them apart measures as the header would.
 * With nothing else in `controls` they need no gap before them.
 * Re-measured when the header or a part of its title row changes size (a
 * longer count, a font that loads late), unless `held`: then it stays put
 * (a drag's long hint is no reason to move the pill under the pointer).
 */
export function useHeaderFit(
  controls: Readonly<Ref<HTMLElement | null | undefined>>,
  extra: () => HTMLElement | readonly (HTMLElement | null | undefined)[] | null | undefined,
  changes: () => unknown,
  held: () => boolean = () => false,
): Readonly<Ref<boolean>> {
  const fits = ref(true)
  let extraWidth = 0
  function measure() {
    if (held()) return
    const span = controls.value
    const header = span?.closest<HTMLElement>('.ik-card__header')
    const actions = span?.closest<HTMLElement>('.ik-card__actions')
    if (!span || !header || !actions) return
    const found = extra()
    const pills = (Array.isArray(found) ? found : [found]).filter((one) => !!one) as HTMLElement[]
    const gap = px(getComputedStyle(span).columnGap)
    if (pills.length)
      extraWidth =
        pills.reduce((sum, one) => sum + one.getBoundingClientRect().width, 0) +
        gap * (pills.length - 1)
    const style = getComputedStyle(header)
    // The actions reach into the header's padding by their overhang (a negative margin).
    const room =
      header.clientWidth -
      px(style.paddingLeft) -
      px(style.paddingRight) -
      px(getComputedStyle(actions).marginRight)
    const inHeader = pills.length > 0 && span.contains(pills[0])
    const own = span.getBoundingClientRect().width
    const before = span.childElementCount ? gap : 0
    const wanted = inHeader || !extraWidth ? own : own + before + extraWidth
    fits.value = Math.ceil(headingWidth(header) + px(style.columnGap) + wanted) <= Math.floor(room)
  }
  const observer =
    typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(() => measure())
  // The header, and each part of its title row: a part that grows while the
  // header keeps its width (a font swap, a longer count) resizes only itself.
  function observe() {
    observer?.disconnect()
    const header = controls.value?.closest<HTMLElement>('.ik-card__header')
    if (!header || !observer) return
    observer.observe(header)
    for (const part of header.querySelector('.ik-card__title-row')?.children ?? [])
      observer.observe(part)
  }
  watch(
    controls,
    () => {
      observe()
      measure()
    },
    { flush: 'post' },
  )
  watch(
    [changes, held],
    () =>
      void nextTick(() => {
        observe()
        measure()
      }),
    { flush: 'post' },
  )
  const fonts = typeof document === 'undefined' ? undefined : document.fonts
  fonts?.addEventListener?.('loadingdone', measure)
  void fonts?.ready.then(measure)
  onBeforeUnmount(() => {
    observer?.disconnect()
    fonts?.removeEventListener?.('loadingdone', measure)
  })
  return fits
}
