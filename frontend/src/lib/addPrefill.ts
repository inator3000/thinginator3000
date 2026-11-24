// What the Add thing dialog starts with on the Things page: what the search
// the page shows pins down, so a Thing added from a search of wanted things
// is wanted, and one added from a tag's, a class's or a place's search is
// found by it. Only what the search names one of: a status, an existing tag,
// a class, a place (or the one Thing its `in:` or `parent:` names); anything
// it leaves open the dialog leaves as it is.
import type { PlaceNode, ThingListItem, ThingRef, ThingStatus } from '../api/contracts'
import type { ThingDraft } from './thingForm'
import { queryTerm, refName, withQueryTerm } from './thingQuery'

export interface AddPrefill {
  /** The draft's start values: its status, its one tag. */
  initial: Partial<ThingDraft>
  /** The one class it gets. */
  classIds: string[]
  /** Where it goes: the place's path from the top, the place last; empty for none. */
  place: ThingRef[]
}

export interface PrefillChoices {
  /** The status the page's Status filter reads from the query; '' for none. */
  status: ThingStatus | ''
  /** The tag the page's Tag filter reads from the query, as the workspace spells it; '' for none. */
  tag: string
  /** The workspace's classes. */
  classes: readonly { id: string; name: string }[]
  /** The workspace's places. */
  places: readonly Pick<PlaceNode, 'id' | 'name' | 'parent_id'>[]
  /** The place the page searches within by its id (the Place filter), if any. */
  within: string
  /** The one Thing the query's `in:` or `parent:` names (`holderSearch`), as
   * the page looked it up: its path from the top, it last; empty for none. */
  holder?: ThingRef[]
}

const key = (name: string) => name.trim().toLowerCase()

/** What `query` (as the page sends it, the default search in it) pins down
 * for a new Thing. Its status and tag are the page's filters' own reading of
 * it, so the dialog never starts other than the filters say. */
export function addPrefill(query: string, choices: PrefillChoices): AddPrefill {
  const initial: Partial<ThingDraft> = {}
  if (choices.status) initial.status = choices.status
  if (choices.tag) initial.tags = [choices.tag]
  return { initial, classIds: classOf(query, choices), place: placeOf(query, choices) }
}

function classOf(query: string, choices: PrefillChoices): string[] {
  const value = queryTerm(query, 'class')?.value
  if (!value) return []
  const ref = refName(value)
  const found = choices.classes.filter((one) => refName(one.name) === ref)
  return found.length === 1 ? [(found[0] as { id: string }).id] : []
}

// The Place filter's place, else the query's `place=` (its whole name) or
// `place:` (a part of it) when one place alone answers it, else the one
// Thing its `in:` or `parent:` names.
function placeOf(query: string, choices: PrefillChoices): ThingRef[] {
  if (choices.within) return pathTo(choices.within, choices.places)
  const term = queryTerm(query, 'place')
  const value = key(term?.value ?? '')
  if (!term) return choices.holder ?? []
  if (!value) return []
  const found = choices.places.filter((one) =>
    term.op === '=' ? key(one.name) === value : key(one.name).includes(value),
  )
  return found.length === 1 ? pathTo((found[0] as { id: string }).id, choices.places) : []
}

/** What finds the Thing the query's one `in:` or `parent:` term names, for
 * the page to look up when Add opens: `name:` for a part of the name, `name=`
 * for the whole of it, as the server reads those two terms. Null where there
 * is nothing to look up: no such term (or both, or one naming several, `a|b`
 * or `*`), or a place the Place filter or a `place` term already says. A
 * Thing goes there only when exactly one Thing answers. */
export function holderSearch(query: string, within: string): string | null {
  if (within || queryTerm(query, 'place')) return null
  const terms = ['in', 'parent'].map((name) => queryTerm(query, name))
  const named = terms.filter((term) => term !== null)
  const [term] = named
  if (named.length !== 1 || !term || !term.value.trim()) return null
  if (term.op !== ':' && term.op !== '=') return null
  return withQueryTerm('', 'name', term.value, term.op)
}

/** A Thing's path from the top, it last, as the dialog's place takes it. */
export function holderPath(
  thing: Pick<ThingListItem, 'id' | 'name' | 'is_place' | 'path'>,
): ThingRef[] {
  return [
    ...thing.path.map((step) => ({ id: step.id, name: step.name, is_place: step.is_place })),
    { id: thing.id, name: thing.name, is_place: thing.is_place },
  ]
}

function pathTo(id: string, places: PrefillChoices['places']): ThingRef[] {
  const byId = new Map(places.map((one) => [one.id, one]))
  const path: ThingRef[] = []
  const seen = new Set<string>()
  for (let at = byId.get(id); at && !seen.has(at.id); at = byId.get(at.parent_id ?? '')) {
    seen.add(at.id)
    path.unshift({ id: at.id, name: at.name, is_place: true })
  }
  return path
}
