import { onBeforeUnmount, type MaybeRefOrGetter, toValue, watch } from 'vue'
import { type RouteLocationNormalized, useRoute } from 'vue-router'

export const APP_TITLE = 'Thinginator3000'

// The name a page shows for its address (a list's name), in place of its
// route's title: kept through a change of the query, not on another path,
// and gone with the page that set it.
let named: { path: string; name: string; page: object } | null = null

/** The router lifecycle's page title for `to` (router.ts). */
export function pageTitle(to: RouteLocationNormalized): string | null {
  if (named && named.path === to.path) return named.name
  return typeof to.meta.title === 'string' ? to.meta.title : null
}

/** The tab names what the page shows once it has read it, as
 * "<name> - Thinginator3000" (the router lifecycle's format); until then, and
 * while there is none, the route's own title stands. */
export function useNamedTitle(name: MaybeRefOrGetter<string | null | undefined>) {
  const route = useRoute()
  const page = {}
  watch(
    () => toValue(name)?.trim() || null,
    (now) => {
      if (now) named = { path: route.path, name: now, page }
      else if (named?.page === page) named = null
      const title = pageTitle(route)
      document.title = title ? `${title} - ${APP_TITLE}` : APP_TITLE
    },
  )
  onBeforeUnmount(() => {
    if (named?.page === page) named = null
  })
}
