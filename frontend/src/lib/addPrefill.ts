// What the Add thing dialog starts with on the Things page: what the search
// the page shows pins down, so a Thing added from a search of wanted things
// is wanted, and one added from a tag's, a class's or a place's search is
// found by it. Only what the search names one of: a status, an existing tag,
// a class, a place; anything it leaves open the dialog leaves as it is.
import type { PlaceNode, ThingRef, ThingStatus } from '../api/contracts'
import type { ThingDraft } from './thingForm'
import { queryTerm, refName } from './thingQuery'

export interface AddPrefill {
  /** The draft's start values: its status, its one tag. */
  initial: Partial<ThingDraft>
  /** The one class it gets. */
  classIds: string[]
  /** Where it goes: the place's path from the top, the place last; empty for none. */
  place: ThingRef[]
}

export interface PrefillChoices {
  /** The workspace's classes. */
  classes: readonly { id: string; name: string }[]
  /** The workspace's tags, by name. */
  tags: readonly string[]
  /** The workspace's places. */
  places: readonly Pick<PlaceNode, 'id' | 'name' | 'parent_id'>[]
  /** The place the page searches within by its id (the Place filter), if any. */
  within: string
}

const STATUSES: readonly string[] = ['owned', 'wanted', 'gone']
const key = (name: string) => name.trim().toLowerCase()

/** What `query` (as the page sends it, the default search in it) pins down for a new Thing. */
export function addPrefill(query: string, choices: PrefillChoices): AddPrefill {
  const initial: Partial<ThingDraft> = {}
  // `status:wanted`; `status:owned|wanted`, `-status:gone` or none leave the form's own.
  const status = key(queryTerm(query, 'status')?.value ?? '')
  if (STATUSES.includes(status)) initial.status = status as ThingStatus
  // A tag matches its whole name in any case: the tag as the workspace spells it.
  const tag = queryTerm(query, 'tag')
  const tagName = tag && choices.tags.filter((name) => key(name) === key(tag.value))
  if (tagName?.length === 1) initial.tags = [tagName[0] as string]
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
// `place:` (a part of it) when one place alone answers it.
function placeOf(query: string, choices: PrefillChoices): ThingRef[] {
  if (choices.within) return pathTo(choices.within, choices.places)
  const term = queryTerm(query, 'place')
  const value = key(term?.value ?? '')
  if (!term || !value) return []
  const found = choices.places.filter((one) =>
    term.op === '=' ? key(one.name) === value : key(one.name).includes(value),
  )
  return found.length === 1 ? pathTo((found[0] as { id: string }).id, choices.places) : []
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
