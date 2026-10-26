// A row of photos that scrolls sideways a photo per view: where it is (first,
// last, which one), paging it by a view, and arrows that hand the keyboard
// focus over when the one pressed has no more to go.
import { computed, nextTick, onBeforeUnmount, ref, watch, type Ref } from 'vue'

/** `scroller` is the row, `prevNav` and `nextNav` hold the arrows (each with a button). */
export function usePhotoStrip(
  scroller: Readonly<Ref<HTMLElement | null>>,
  prevNav: Readonly<Ref<HTMLElement | null>>,
  nextNav: Readonly<Ref<HTMLElement | null>>,
  count: () => number,
) {
  const atStart = ref(true)
  const atEnd = ref(true)
  const current = ref(0)

  function measure() {
    const el = scroller.value
    if (!el) return
    const end = el.scrollWidth - el.clientWidth
    atStart.value = el.scrollLeft <= 1
    atEnd.value = el.scrollLeft >= end - 1
    current.value = Math.min(count() - 1, Math.round(el.scrollLeft / Math.max(el.clientWidth, 1)))
  }

  function page(direction: 1 | -1) {
    const el = scroller.value
    el?.scrollBy({ left: direction * el.clientWidth, behavior: 'smooth' })
  }

  const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => measure())
  watch(scroller, (el, old) => {
    if (old) resize?.unobserve(old)
    if (el) resize?.observe(el)
    measure()
  })
  watch(count, () => void nextTick(measure))
  onBeforeUnmount(() => resize?.disconnect())

  // Both arrows stay while the row overflows; the one with no more that way is
  // hidden. If it had the keyboard focus, the focus moves to the other arrow
  // once that one is shown (one scroll can go from start to end), instead of
  // falling back to the page.
  const overflows = computed(() => !(atStart.value && atEnd.value))
  function handOver(spent: HTMLElement | null, other: HTMLElement | null) {
    if (!spent?.contains(document.activeElement)) return
    void nextTick(() => {
      // Both arrows are gone if the row stopped overflowing meanwhile.
      const target = other?.isConnected
        ? other.querySelector<HTMLButtonElement>('button:not(:disabled)')
        : null
      ;(target ?? scroller.value?.querySelector('button'))?.focus()
    })
  }
  watch(atStart, (start) => start && handOver(prevNav.value, nextNav.value), { flush: 'pre' })
  watch(atEnd, (end) => end && handOver(nextNav.value, prevNav.value), { flush: 'pre' })

  return { atStart, atEnd, current, overflows, measure, page }
}
