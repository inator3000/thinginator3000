import type { Tag } from '../api/contracts'

/** How deep tags go, as the server allows: a tag at the top is level 1. */
export const TAG_DEPTH_MAX = 5

export interface TagNode {
  tag: Tag
  /** 0 at the top. */
  depth: number
  /** The names from the top down to this tag. */
  path: string[]
}

const byName = (a: Tag, b: Tag) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' })

/**
 * The tags as a tree, each before the tags under it, by name at each level.
 * A tag whose parent is not among them is at the top.
 */
export function tagTree(tags: readonly Tag[]): TagNode[] {
  const ids = new Set(tags.map((tag) => tag.id))
  const children = new Map<string | null, Tag[]>()
  for (const tag of tags) {
    const parent = tag.parent_id && ids.has(tag.parent_id) ? tag.parent_id : null
    children.set(parent, [...(children.get(parent) ?? []), tag])
  }
  const out: TagNode[] = []
  const seen = new Set<string>()
  const walk = (parent: string | null, depth: number, path: string[]) => {
    for (const tag of [...(children.get(parent) ?? [])].sort(byName)) {
      if (seen.has(tag.id)) continue
      seen.add(tag.id)
      const here = [...path, tag.name]
      out.push({ tag, depth, path: here })
      walk(tag.id, depth + 1, here)
    }
  }
  walk(null, 0, [])
  return out
}

/** The tag and every tag under it, however deep. */
export function tagAndBelow(tags: readonly Tag[], id: string): Set<string> {
  const below = new Set([id])
  let grew = true
  while (grew) {
    grew = false
    for (const tag of tags) {
      if (tag.parent_id && below.has(tag.parent_id) && !below.has(tag.id)) {
        below.add(tag.id)
        grew = true
      }
    }
  }
  return below
}

/** A tag's place in the tree, written out: "Electronics › Cables". */
export function tagPathText(path: readonly string[]): string {
  return path.join(' › ')
}
