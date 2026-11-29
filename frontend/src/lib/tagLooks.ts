import { ref } from 'vue'
import { api, workspaceStore } from '../api/client'
import type { Tag, TagColor } from '../api/contracts'

/**
 * How a tag is drawn: its icon (a name of the kit's icon set or one emoji) and
 * its colour (one of `TAG_COLORS`). A tag without them is drawn as every tag
 * always was: the tag glyph, the chip's own grey.
 */
export interface TagLook {
  icon: string | null
  color: TagColor | null
}

/** The colours a tag can have, in the order the picker shows them, each the chip's ink. */
export const TAG_COLORS: readonly { value: TagColor; label: string; css: string }[] = [
  { value: 'red', label: 'Red', css: '#e5484d' },
  { value: 'orange', label: 'Orange', css: '#f76b15' },
  { value: 'yellow', label: 'Yellow', css: '#d9a200' },
  { value: 'green', label: 'Green', css: '#30a46c' },
  { value: 'teal', label: 'Teal', css: '#12a594' },
  { value: 'blue', label: 'Blue', css: '#3e7bfa' },
  { value: 'purple', label: 'Purple', css: '#8e4ec6' },
  { value: 'pink', label: 'Pink', css: '#d6409f' },
  { value: 'grey', label: 'Gray', css: '#8b8d98' },
]

/** The CSS colour a tag's chip is drawn in; '' (the chip's own) for none. */
export function tagColorCss(color: TagColor | null | undefined): string {
  return TAG_COLORS.find((one) => one.value === color)?.css ?? ''
}

/** A tag's name as the server matches it: whatever its case. */
function tagKey(name: string): string {
  return name.trim().toLowerCase()
}

// The active workspace's tags by name, read once per workspace; a switch
// forgets the old one's at once, and an answer for a workspace left meanwhile
// is dropped.
const looks = ref(new Map<string, TagLook>())
let lookedFor: string | null = null
let pending: Promise<void> | null = null

function workspaceKey(): string {
  return String(workspaceStore.activeWorkspaceId ?? '')
}

/**
 * What a page that read a workspace's tags learned: every chip draws it, as
 * long as that workspace is the active one (tags of another are ignored).
 */
export function rememberTags(workspaceId: string, tags: readonly Tag[]) {
  if (workspaceId !== workspaceKey()) return
  lookedFor = workspaceId
  looks.value = new Map(
    tags.map((tag) => [tagKey(tag.name), { icon: tag.icon ?? null, color: tag.color ?? null }]),
  )
}

/** Read the active workspace's tags unless they are read already; a failed read draws plain chips. */
export function loadTagLooks(): Promise<void> {
  const key = workspaceKey()
  if (lookedFor === key) return pending ?? Promise.resolve()
  lookedFor = key
  looks.value = new Map()
  const read = api
    .tags(key ? { workspace: false, headers: { 'X-Workspace-ID': key } } : {})
    .then((tags) => {
      if (lookedFor === key) rememberTags(key, tags)
    })
    .catch(() => undefined)
    .finally(() => {
      if (pending === read) pending = null
    })
  pending = read
  return read
}

/** How the tag of this name is drawn; null: as a tag always was. */
export function tagLook(name: string): TagLook | null {
  return looks.value.get(tagKey(name)) ?? null
}

export function resetTagLooks() {
  looks.value = new Map()
  lookedFor = null
  pending = null
}
