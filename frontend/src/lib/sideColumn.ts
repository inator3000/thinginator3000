import {
  computed,
  type ComputedRef,
  inject,
  type InjectionKey,
  onScopeDispose,
  provide,
  shallowReactive,
} from 'vue'

// The Thing page's side column on a desktop: the photo over Purchase &
// warranty, Notes, Documents and Maintenance. Each card decides on its own
// whether it shows (view mode leaves out an empty one), so each says so here,
// and with none showing the page draws no column: the main one takes the width.
type Place = 'photo' | 'stack'
type Card = { place: Place; shown: () => boolean }
const KEY: InjectionKey<Set<Card>> = Symbol('side-column')

export function provideSideColumn(): Record<Place, ComputedRef<boolean>> {
  const cards = shallowReactive(new Set<Card>())
  provide(KEY, cards)
  const any = (place: Place) =>
    computed(() => [...cards].some((card) => card.place === place && card.shown()))
  return { photo: any('photo'), stack: any('stack') }
}

/** A side card says whether it shows; without the page around it (a test of the card) nothing listens. */
export function useSideCard(shown: () => boolean, place: Place = 'stack') {
  const cards = inject(KEY, null)
  if (!cards) return
  const card = { place, shown }
  cards.add(card)
  onScopeDispose(() => cards.delete(card))
}
