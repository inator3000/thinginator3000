import type { PlaceNode, ThingCover, ThingRef, ThingSummary } from '../api/contracts'

type TreeNode = Pick<PlaceNode, 'id' | 'name' | 'parent_id'> & Partial<Pick<PlaceNode, 'cover'>>

/** A place of the picker's tree, with how deep it sits and its path from the top. */
export type PlaceRow = {
  id: string
  name: string
  depth: number
  path: ThingRef[]
  cover: ThingCover | null
}

/**
 * The places as a tree, each under its parent, siblings in the order they come
 * (the server's: by name). A place under one of `blocked` is left out with it:
 * nothing goes into itself or into what it holds.
 */
export function placeRows(
  nodes: readonly TreeNode[],
  blocked: ReadonlySet<string> = new Set(),
): PlaceRow[] {
  const ids = new Set(nodes.map((node) => node.id))
  const children = new Map<string | null, TreeNode[]>()
  for (const node of nodes) {
    // A parent the tree does not hold (a stale answer) puts the place at the top.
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
      walk(node.id, [...path, { id: node.id, name: node.name, is_place: true }])
    }
  }
  walk(null, [])
  return rows
}

/** Whether a found Thing may take `moving`: neither it nor anything inside it. */
export function canHold(found: Pick<ThingSummary, 'id' | 'path'>, moving: string | null): boolean {
  return found.id !== moving && !found.path.some((ref) => ref.id === moving)
}
