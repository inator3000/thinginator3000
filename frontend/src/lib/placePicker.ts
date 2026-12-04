import { workspaceStore } from '../api/client'
import type { PlaceNode, ThingCover, ThingRef, ThingSummary } from '../api/contracts'

type TreeNode = Pick<PlaceNode, 'id' | 'name' | 'parent_id'> & Partial<Pick<PlaceNode, 'cover'>>

/** A Thing of the picker's tree (one that holds Things), with how deep it sits and its path from the top. */
export type PlaceRow = {
  id: string
  name: string
  depth: number
  path: ThingRef[]
  cover: ThingCover | null
}

/**
 * The Things that hold Things as a tree, each under its parent, siblings in
 * the order they come (the server's: by name). One under one of `blocked` is
 * left out with it: nothing goes into itself or into what it holds.
 */
export function placeRows(
  nodes: readonly TreeNode[],
  blocked: ReadonlySet<string> = new Set(),
): PlaceRow[] {
  const ids = new Set(nodes.map((node) => node.id))
  const children = new Map<string | null, TreeNode[]>()
  for (const node of nodes) {
    // A parent the tree does not hold (a stale answer) puts the Thing at the top.
    const parent = node.parent_id && ids.has(node.parent_id) ? node.parent_id : null
    children.set(parent, [...(children.get(parent) ?? []), node])
  }
  const rows: PlaceRow[] = []
  const seen = new Set<string>()
  const walk = (parent: string | null, path: ThingRef[]) => {
    for (const node of children.get(parent) ?? []) {
      if (blocked.has(node.id) || seen.has(node.id)) continue
      seen.add(node.id)
      rows.push({
        id: node.id,
        name: node.name,
        depth: path.length,
        path,
        cover: node.cover ?? null,
      })
      walk(node.id, [...path, { id: node.id, name: node.name }])
    }
  }
  walk(null, [])
  return rows
}

/** Whether a found Thing may take `moving`: neither it nor anything inside it. */
export function canHold(found: Pick<ThingSummary, 'id' | 'path'>, moving: string | null): boolean {
  return found.id !== moving && !found.path.some((ref) => ref.id === moving)
}

// The Things last picked to put something in, remembered on this device for
// each workspace, the latest first: the picker offers them before the rest.
const RECENT_KEY = 'thinginator.picker.recent.'
const RECENT_KEPT = 5
const recentKey = () => `${RECENT_KEY}${workspaceStore.activeWorkspaceId ?? ''}`

/** The ids of the Things last picked as where something goes, the latest first. */
export function recentParents(): string[] {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(recentKey()) ?? '[]')
    return Array.isArray(kept)
      ? kept.filter((one): one is string => typeof one === 'string' && !!one).slice(0, RECENT_KEPT)
      : []
  } catch {
    return []
  }
}

/** Remembers `id` as the latest Thing picked as where something goes. */
export function rememberParent(id: string): void {
  const ids = [id, ...recentParents().filter((one) => one !== id)].slice(0, RECENT_KEPT)
  try {
    localStorage.setItem(recentKey(), JSON.stringify(ids))
  } catch {
    // Kept for this visit only.
  }
}

/**
 * What a search found, as the picker offers it: the Things picked lately
 * first (the latest first), then those that hold Things already, then the
 * rest, each group in the order found.
 */
export function rankedFound<T extends Pick<ThingSummary, 'id' | 'children_count'>>(
  found: readonly T[],
  recent: readonly string[],
): T[] {
  const rank = (item: T) => {
    const at = recent.indexOf(item.id)
    if (at >= 0) return at
    return item.children_count > 0 ? RECENT_KEPT : RECENT_KEPT + 1
  }
  return found
    .map((item, index) => ({ item, index }))
    .sort((a, b) => rank(a.item) - rank(b.item) || a.index - b.index)
    .map(({ item }) => item)
}

/** The tree's rows picked lately, the latest first, as `rows` has them. */
export function recentRows(rows: readonly PlaceRow[], recent: readonly string[]): PlaceRow[] {
  const byId = new Map(rows.map((row) => [row.id, row]))
  return recent.flatMap((id) => {
    const row = byId.get(id)
    return row ? [row] : []
  })
}
