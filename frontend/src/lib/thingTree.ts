import type { ThingClass, ThingListItem, ThingPathStep, ThingRef } from '../api/contracts'

// The Things page's Tree view: from the top level down, the places (and
// Things) the matches are in, only the branches that lead to one, the matches
// in them. A node's own contents load when it is opened, a level at a time.

export interface TreeNode {
  id: string
  name: string
  isPlace: boolean
  /** Sold, given or thrown away: a gone Thing on the way can still hold others. */
  gone: boolean
  /** The Thing as listed: a match, or a node whose parent's contents were loaded. */
  thing: ThingListItem | null
  match: boolean
  /** The children known to lead to a match (or, with all places, every place), in the order they came. */
  branch: string[]
}

export interface TreeForest {
  roots: string[]
  nodes: Map<string, TreeNode>
}

/** A place of the workspace's place tree, parents first (`GET /places/tree`). */
export interface PlaceStep {
  id: string
  name: string
  /** Where it really is, top first: the Things that are not places included. */
  path: readonly ThingPathStep[]
  /** A gone place is still listed: it can hold others. */
  status: ThingPathStep['status']
}

/**
 * The matches loaded so far as a forest; a page more re-shapes it. `places`:
 * every place of the workspace as well, empty ones too, the matches hung in
 * them (All places), each where it really is: a shelf in a cabinet that is
 * not a place hangs under the cabinet. Every node hangs in one place only.
 * `placesOnly`: the places alone, in the order of the matches (places
 * too), a shelf in a cabinet hung in the place the cabinet is in.
 */
export function treeForest(
  matches: readonly ThingListItem[],
  places: readonly PlaceStep[] = [],
  { placesOnly = false } = {},
): TreeForest {
  const nodes = new Map<string, TreeNode>()
  const roots: string[] = []
  const parentOf = new Map<string, string | null>()
  const node = (ref: ThingRef & { status?: ThingPathStep['status'] }): TreeNode => {
    let found = nodes.get(ref.id)
    if (!found) {
      found = {
        id: ref.id,
        name: ref.name,
        isPlace: ref.is_place,
        gone: ref.status === 'gone',
        thing: null,
        match: false,
        branch: [],
      }
      nodes.set(ref.id, found)
    }
    return found
  }
  // Hangs `child` under `parent` (null: a root), from wherever it hung before.
  const hang = (parent: TreeNode | null, child: string) => {
    const before = parentOf.get(child)
    if (before === (parent?.id ?? null)) return
    if (before === null) roots.splice(roots.indexOf(child), 1)
    else if (before !== undefined) {
      const old = nodes.get(before) as TreeNode
      old.branch.splice(old.branch.indexOf(child), 1)
    }
    parentOf.set(child, parent?.id ?? null)
    if (parent) parent.branch.push(child)
    else roots.push(child)
  }
  const hangAlong = (path: PlaceStep['path'], id: string) => {
    let parent: TreeNode | null = null
    for (const step of path) {
      if (placesOnly && !step.is_place) continue
      const next = node(step)
      hang(parent, next.id)
      parent = next
    }
    hang(parent, id)
  }
  const hangPlaces = () => {
    for (const place of places) {
      hangAlong(place.path, node({ ...place, is_place: true }).id)
    }
  }
  // The places hung first keep the workspace's order; the places alone
  // (the matches are places) come in the list's, the rest after them.
  if (!placesOnly) hangPlaces()
  for (const thing of matches) {
    const self = node(thing)
    self.thing = thing
    self.match = true
    self.gone = thing.status === 'gone'
  }
  for (const thing of matches) hangAlong(thing.path, thing.id)
  if (placesOnly) hangPlaces()
  return { roots, nodes }
}

/**
 * A hand-picked list's tree: its Things are the top level, in the list's
 * own order, with no places above them; each opens into what is inside it.
 */
export function listForest(matches: readonly ThingListItem[]): TreeForest {
  const nodes = new Map<string, TreeNode>()
  const roots: string[] = []
  for (const thing of matches) {
    if (nodes.has(thing.id)) continue
    nodes.set(thing.id, {
      id: thing.id,
      name: thing.name,
      isPlace: thing.is_place,
      gone: thing.status === 'gone',
      thing,
      match: true,
      branch: [],
    })
    roots.push(thing.id)
  }
  return { roots, nodes }
}

/**
 * Where a row folds a chain of places into one ("Office › Rack"): a place on
 * the way to the matches whose only child shown is a place too. It stops at a
 * match, at a node holding more than one, at one whose whole contents were
 * asked for, and at one the caller keeps whole (`keep`: unfolded by hand, say). It never folds into a
 * Thing that is not a place, nor to or from a gone one, which keeps a row
 * that says so.
 */
export function foldedChain(
  nodes: ReadonlyMap<string, TreeNode>,
  id: string,
  keep: (id: string) => boolean,
): string[] {
  const chain = [id]
  let at = nodes.get(id)
  while (at && !at.match && at.isPlace && !at.gone && at.branch.length === 1 && !keep(at.id)) {
    const next = nodes.get(at.branch[0] as string)
    if (!next || next.match || !next.isPlace || next.gone || chain.includes(next.id)) break
    chain.push(next.id)
    at = next
  }
  return chain
}

/**
 * Slotted Things first, in their slot's order; then places; then the rest:
 * each by name, or (`byName` false) in the order they came, the page's sort.
 */
export function contentsOrder(
  items: readonly ThingListItem[],
  slotOrder: ReadonlyMap<string, number>,
  { byName = true } = {},
): ThingListItem[] {
  const rank = (thing: ThingListItem) =>
    thing.slot_field_id
      ? (slotOrder.get(thing.slot_field_id) ?? 0)
      : 1000 + (thing.is_place ? 0 : 1)
  const names = (a: ThingListItem, b: ThingListItem) =>
    byName ? a.name.localeCompare(b.name, undefined, { numeric: true }) : 0
  return [...items].sort((a, b) => rank(a) - rank(b) || names(a, b))
}

/** A slot's name by its field id (CPU, RAM), from the workspace's classes. */
export function slotNamesOf(classes: readonly ThingClass[]): Map<string, string> {
  return new Map(
    classes.flatMap((one) =>
      one.fields.filter((f) => f.type === 'item').map((f) => [f.id, f.name] as const),
    ),
  )
}

/** A slot's place among its class's slots, what fills a slot first in a Thing's contents. */
export function slotOrderOf(classes: readonly ThingClass[]): Map<string, number> {
  return new Map(
    classes.flatMap((one) =>
      one.fields.filter((f) => f.type === 'item').map((f, index) => [f.id, index] as const),
    ),
  )
}
