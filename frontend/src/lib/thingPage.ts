// The Thing page's data: the Thing, what is inside it and its history, and
// how a save, a status change or a file change brings them up to date.
import { ref, watch, type Ref } from 'vue'
import { useCursorPager, useScopedLoader } from '@inator3000/ui-kit/v2'
import { isNotFoundFailure, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { HistoryKind, Thing, ThingEvent, ThingStatus, ThingSummary } from '../api/contracts'
import { useStoredSort } from './view'

// What "Inside" lists while the gone ones are left out.
const KEPT: ThingStatus[] = ['owned', 'wanted']

export function useThingPage(thingId: Readonly<Ref<string>>) {
  const thing = ref<Thing | null>(null)
  const missing = ref(false)
  const statusError = ref('')
  const duplicateError = ref('')
  // The Thing whose copy is on its way: one at a time for it, none held up for the next.
  let duplicating: string | null = null
  // A save went through but the page could not reload what changed around it.
  const refreshFailure = ref('')

  const loader = useScopedLoader({
    // Reset only when the route moves to another Thing: a reload after a save
    // keeps the page (and its scroll position, photos and documents) in place,
    // and a reload that fails keeps the Thing on screen.
    scope: () => thingId.value || null,
    load: (id: string, { signal }) => api.getThing(id, { signal }),
    apply: (loaded) => {
      thing.value = loaded
      missing.value = false
      refreshFailure.value = ''
    },
    reset: () => {
      thing.value = null
      missing.value = false
      refreshFailure.value = ''
    },
    errorMessage: (error) => {
      missing.value = isNotFoundFailure(error)
      return requestFailureMessage(error, 'This thing could not be loaded')
    },
  })

  // How "Inside" is sorted, one choice for every Thing's page; the gone
  // Things it holds wait at the end until asked for, on this page only.
  const insideSort = useStoredSort('thinginator.inside.sort')
  const showGone = ref(false)
  const goneInside = ref(0)
  async function countGone(id: string, signal: AbortSignal) {
    try {
      const gone = await api.listThings(
        { parent_id: id, slotted: false, status: ['gone'], limit: 1 },
        { signal },
      )
      if (thingId.value === id) goneInside.value = gone.total
    } catch {
      // The row to show them waits for the next reload.
    }
  }
  const inside = useCursorPager<ThingSummary>({
    fetchPage: async (cursor, { signal }) => {
      const id = thingId.value
      // Things in a slot show in their class's block; "Inside" is the rest.
      const [page] = await Promise.all([
        api.listThings(
          {
            parent_id: id,
            slotted: false,
            status: showGone.value ? undefined : KEPT,
            sort: insideSort.field.value,
            direction: insideSort.direction.value,
            limit: 50,
            cursor: cursor ?? undefined,
          },
          { signal },
        ),
        cursor ? null : countGone(id, signal),
      ])
      return page
    },
    errorMessage: (error) => requestFailureMessage(error, 'What is inside could not be loaded'),
  })
  // Gone Things wait again on the next Thing's page; set at once, so the
  // watcher below sees that change with the new id and leaves the load to it.
  watch(
    thingId,
    () => {
      showGone.value = false
    },
    { flush: 'sync' },
  )
  watch([insideSort.field, insideSort.direction, showGone, thingId], (now, before) => {
    // Another Thing loads its own pages below.
    if (now[3] !== before[3]) return
    if (thingId.value) void inside.reset()
  })
  // A sort by a field the workspace leaves out goes back to names.
  watch(
    () => thing.value?.hidden_fields,
    (hidden) => {
      if (hidden) insideSort.leaveOut(hidden)
    },
  )

  // History's filter: all of it, the maintenance only or the Thing's own changes.
  const historyKind = ref<HistoryKind>('all')
  const history = useCursorPager<ThingEvent>({
    fetchPage: (cursor, { signal }) =>
      api.thingEvents(
        thingId.value,
        { cursor, limit: 20, ...(historyKind.value === 'all' ? {} : { kind: historyKind.value }) },
        { signal },
      ),
    errorMessage: (error) => requestFailureMessage(error, 'History could not be loaded'),
  })
  watch(historyKind, () => {
    history.clear()
    if (thingId.value) void history.reset()
  })
  watch(
    thingId,
    (id) => {
      // The route reuses this page from one Thing to the next: drop the last
      // Thing's children and history at once, not when the new pages arrive.
      goneInside.value = 0
      // A new Thing's History shows all of it (the watch above reloads it once).
      historyKind.value = 'all'
      for (const pager of [inside, history]) {
        pager.clear()
        if (id) void pager.reset()
      }
      duplicateError.value = ''
      statusError.value = ''
    },
    { immediate: true },
  )

  // A modal saved. A Thing it returns is this page's (not a new Thing added
  // inside): shown at once, then the page reloads quietly for the counts,
  // slots and history around it.
  async function refresh(next?: Thing) {
    const id = thingId.value
    if (next?.id === id) thing.value = next
    const reloaded = await loader.load()
    if (thingId.value !== id) return
    if (!reloaded)
      refreshFailure.value =
        'Saved, but the page could not be refreshed. Reload it to see the change.'
    void inside.reset()
    void history.reset()
  }

  // A photo or document changed: the cover, the counts and the history follow.
  function filesChanged() {
    void history.reset()
    void loader.load()
  }

  /** Whether the status was changed; `note` says why, on its history entry; `alsoInside`:
   * everything inside takes it too (`status_inside`). A failure is
   * shown only while `current()` holds: the question that asked is still the one open. */
  async function setStatus(
    status: ThingStatus,
    note = '',
    current: () => boolean = () => true,
    alsoInside = false,
  ): Promise<boolean> {
    if (!thing.value) return false
    const id = thing.value.id
    statusError.value = ''
    try {
      const updated = await api.updateThing(id, {
        status,
        ...(note ? { status_note: note } : {}),
        ...(alsoInside ? { status_inside: true } : {}),
      })
      // The page may show another Thing by now.
      if (thingId.value !== id) return true
      thing.value = updated
      // A reload sent before this change (after a save) must not put the old
      // status back: a new one supersedes it.
      void loader.load()
      void history.reset()
      // What is inside changed as well: the Inside card (its first page re-counts the gone).
      if (alsoInside) void inside.reset()
      return true
    } catch (error) {
      // Not on another Thing's page, nor under a question asked since.
      if (thingId.value === id && current())
        statusError.value = requestFailureMessage(error, 'The status could not be changed')
      return false
    }
  }

  /** A copy of this Thing beside it; `null` when none was made (why, in `duplicateError`)
   * or when the page has moved on meanwhile. */
  async function duplicate(): Promise<Thing | null> {
    const id = thing.value?.id
    if (!id || duplicating === id) return null
    duplicating = id
    duplicateError.value = ''
    // Off the Thing pages `thingId` reads empty: that drops a late answer too.
    const here = () => thingId.value === id
    try {
      const copy = await api.duplicateThing(id)
      return here() ? copy : null
    } catch (error) {
      if (here())
        duplicateError.value = requestFailureMessage(error, 'The thing could not be duplicated')
      return null
    } finally {
      if (duplicating === id) duplicating = null
    }
  }

  // A class modal saved this Thing.
  function applied(next: Thing) {
    if (next.id !== thingId.value) return
    thing.value = next
    // As in setStatus: supersede a reload sent before this change.
    void loader.load()
    void history.reset()
  }

  return {
    thing,
    missing,
    statusError,
    duplicateError,
    refreshFailure,
    loader,
    inside,
    insideSort,
    showGone,
    goneInside,
    history,
    historyKind,
    refresh,
    filesChanged,
    setStatus,
    duplicate,
    applied,
  }
}
