import { useStoredChoice } from '@inator/ui-kit'
import { watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

export type ThingView = 'rows' | 'cards'
const THING_VIEWS: readonly ThingView[] = ['rows', 'cards']

/**
 * The rows/cards choice of every Things list: remembered between visits, and
 * `?view=cards` in the address (a shared link opens as it was sent).
 */
export function useThingView() {
  const route = useRoute()
  const router = useRouter()
  const view = useStoredChoice<ThingView>('thinginator.view', THING_VIEWS, 'rows')
  const fromQuery = () => {
    const value = route.query.view
    if (value === 'rows' || value === 'cards') view.value = value
  }
  fromQuery()
  watch(() => route.query.view, fromQuery)
  watch(view, (next) => {
    const shown = next === 'rows' ? undefined : next
    if (route.query.view !== shown) {
      void router.replace({ query: { ...route.query, view: shown } })
    }
  })
  return view
}
