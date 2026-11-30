import type { Tag } from '../api/contracts'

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

/**
 * The rows of the tree a search shows: each tag whose name has every word
 * (`matchesWords`), and the tags above one, so it shows where it sits.
 * `match` is false for a tag shown only for one under it. No words: all of
 * them, each a match.
 */
export function tagTreeMatching(
  nodes: readonly TagNode[],
  matches: (tag: Tag) => boolean,
): (TagNode & { match: boolean })[] {
  const byId = new Map(nodes.map((node) => [node.tag.id, node.tag]))
  const matched = new Set(nodes.filter((node) => matches(node.tag)).map((node) => node.tag.id))
  const shown = new Set<string>()
  for (const id of matched) {
    let at: Tag | undefined = byId.get(id)
    while (at && !shown.has(at.id)) {
      shown.add(at.id)
      at = at.parent_id ? byId.get(at.parent_id) : undefined
    }
  }
  return nodes
    .filter((node) => shown.has(node.tag.id))
    .map((node) => ({ ...node, match: matched.has(node.tag.id) }))
}
