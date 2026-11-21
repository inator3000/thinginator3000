import type { ThingListItem, ThingRef } from '../api/contracts'

// The Things page's Tree view: from the top level down, the places (and
// Things) the matches are in, only the branches that lead to one, the matches
// in them. A node's own contents load when it is opened, a level at a time.

export interface TreeNode {
  id: string
  name: string
  isPlace: boolean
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
  /** The nearest place it is in (a place in a server hangs under the server's place). */
  parent_id: string | null
}

/**
 * The matches loaded so far as a forest; a page more re-shapes it. `places`:
 * every place of the workspace as well, empty ones too, the matches hung in
 * them (All places). A match's path is where it really is: a place the place
 * tree lifted past a Thing that is not a place (a shelf in a cabinet that is
 * a Thing) moves under that Thing once a match's path shows it.
 */
export function treeForest(
  matches: readonly ThingListItem[],
  places: readonly PlaceStep[] = [],
): TreeForest {
  const nodes = new Map<string, TreeNode>()
  const roots: string[] = []
  const parentOf = new Map<string, string | null>()
  const node = (ref: ThingRef): TreeNode => {
    let found = nodes.get(ref.id)
    if (!found) {
      found = {
        id: ref.id,
        name: ref.name,
        isPlace: ref.is_place,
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
  for (const place of places) {
    const self = node({ id: place.id, name: place.name, is_place: true })
    const parent = place.parent_id ? nodes.get(place.parent_id) : undefined
    hang(parent ?? null, self.id)
  }
  for (const thing of matches) {
    const self = node(thing)
    self.thing = thing
    self.match = true
  }
  for (const thing of matches) {
    let parent: TreeNode | null = null
    for (const step of thing.path) {
      const next = node(step)
      hang(parent, next.id)
      parent = next
    }
    hang(parent, thing.id)
  }
  return { roots, nodes }
}

/**
 * Where a row folds a chain of places into one ("Office › Rack"): a place on
 * the way to the matches whose only child shown is a place too. It stops at a
 * match, at a node holding more than one, at one whose whole contents were
 * asked for, and at one unfolded by hand (`keep`). It never folds into a
 * Thing that is not a place.
 */
export function foldedChain(
  nodes: ReadonlyMap<string, TreeNode>,
  id: string,
  keep: (id: string) => boolean,
): string[] {
  const chain = [id]
  let at = nodes.get(id)
  while (at && !at.match && at.isPlace && at.branch.length === 1 && !keep(at.id)) {
    const next = nodes.get(at.branch[0] as string)
    if (!next || next.match || !next.isPlace || chain.includes(next.id)) break
    chain.push(next.id)
    at = next
  }
  return chain
}

/** Slotted Things first, in their slot's order; then places; then by name. */
export function contentsOrder(
  items: readonly ThingListItem[],
  slotOrder: ReadonlyMap<string, number>,
): ThingListItem[] {
  const rank = (thing: ThingListItem) =>
    thing.slot_field_id
      ? (slotOrder.get(thing.slot_field_id) ?? 0)
      : 1000 + (thing.is_place ? 0 : 1)
  return [...items].sort(
    (a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name, undefined, { numeric: true }),
  )
}
