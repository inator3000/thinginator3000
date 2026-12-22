<script setup lang="ts">
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  onUpdated,
  reactive,
  ref,
  useSlots,
  watch,
} from 'vue'
import { useRouter } from 'vue-router'
import {
  ActionMenu,
  type ActionMenuOption,
  Icon,
  type ListKeysOptions,
  type PageAutoLoadPager,
  ToneChip,
  useListKeys,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { PlaceNode, ThingListItem, ThingRef, ThingStatus } from '../api/contracts'
import { contentsOrder, foldedChain, listForest, type TreeNode, treeForest } from '../lib/thingTree'
import { thingSubtitle } from '../lib/things'
import ThingPath from './ThingPath.vue'
import ThingThumb from './ThingThumb.vue'
import ThingTreeMore from './ThingTreeMore.vue'

// The Things page's Tree view: the Things the matches are in, from the top
// level down, the matches in them, and what is inside each, opened a level at
// a time, or every level at once (Open all). With no search (`browse`) each
// node opened shows all it holds; under one, a Thing on the way shows its
// matches and says how many more it holds. A flat list of treeitems, each
// with its aria-level, so the keys walk what is shown.
//
// A hand-picked list's Tree view (`roots`) is the same tree with its Things
// as the top level, in the list's own order and with nothing above them:
// each says where it lives, carries its note, and opens into what is inside
// it. Its rows take the list's own buttons (`actions`: drag, ↑ ↓, ⋮) and the
// list's reorder attributes (`rowAttrs`), so the list is moved in the tree
// as it is in its cards.
const props = withDefaults(
  defineProps<{
    matches: readonly ThingListItem[]
    /** A slot's name by its field id (CPU, RAM), for the Things filling one. */
    slotNames: ReadonlyMap<string, string>
    slotOrder: ReadonlyMap<string, number>
    /** The workspace's Things that hold Things, parents first: how many each holds. */
    places: readonly PlaceNode[]
    /** A row's menu has "Add inside". */
    canAdd?: boolean
    /** Selecting: the matches picked. */
    picked?: ReadonlySet<string>
    /** A match is one to pick (an editor's): a click goes to the page's selection; else it opens. */
    pickable?: boolean
    /** A match's figure the list is sorted by (a price, a date), in place of its count. */
    figure?: (thing: ThingListItem) => string
    /** A match's value the list is sorted by, named, in place of its maker and model. */
    sorted?: (thing: ThingListItem) => string
    /** `matches` is the list drawn before with a page more after it: draw it on from what was drawn. */
    appended?: (matches: readonly ThingListItem[]) => boolean
    /**
     * What the list finds, its order left out (the search, the place): a new
     * list of the same one is the same Things in another order, drawn in it
     * with what is open kept; another search shows every level open again.
     * None (a hand-picked list): what is open stays as it is.
     */
    search?: string
    /**
     * The page's sort as its `sort:` terms (`sort:price:desc`): a node's
     * contents come in it, those the sort says nothing of by name, as the
     * page's list. None: by name.
     */
    order?: string
    /**
     * Counts what the page did to the Things themselves (a bulk action, its
     * undo, an import): the list that comes after one finds what was loaded
     * of the nodes' contents out of date, and it is asked for again.
     */
    revision?: number
    /** A hand-picked list: `matches` are the top level, in their order, with nothing above them. */
    roots?: boolean
    /**
     * No search or filter narrows the list: there is nothing to keep out, so
     * each node opened shows all it holds, with no "+N not matching" to ask for.
     */
    browse?: boolean
    /**
     * A page more of matches is still to come: what a level holds beyond the
     * matches drawn may be among them, so it reads "+N more inside", not
     * "+N not matching".
     */
    partial?: boolean
    /** What a screen reader calls the tree. */
    label?: string
    /** A top-level Thing's note in a hand-picked list, a line of its own. */
    note?: (thing: ThingListItem) => string
    /** A top-level Thing's flag ("Reserved · Anna"), a chip on its second line. */
    flag?: (thing: ThingListItem) => string
    /** Attributes on a top-level Thing's row: a list's `useReorder` item. */
    rowAttrs?: (thing: ThingListItem, index: number) => Record<string, unknown>
    /** How wide every row's end is: as wide as the widest `actions` it holds. */
    endWidth?: string
    /**
     * The page's part of the rows' keys (`useListKeys`): the Things page's
     * `page` (its search, the Thing worked on last) and the selection's Space
     * and Shift+arrows on the matches. Read once, as the tree is made.
     */
    keys?: Partial<ListKeysOptions>
  }>(),
  {
    picked: undefined,
    pickable: false,
    canAdd: false,
    figure: () => '',
    sorted: () => '',
    appended: () => false,
    search: undefined,
    order: '',
    revision: 0,
    roots: false,
    browse: false,
    partial: false,
    label: 'Things by where they are',
    note: () => '',
    flag: () => '',
    rowAttrs: undefined,
    endWidth: undefined,
    keys: undefined,
  },
)
defineSlots<{ actions?: (props: { thing: ThingListItem; index: number }) => unknown }>()
const slots = useSlots()
const emit = defineEmits<{
  press: [event: MouseEvent | KeyboardEvent, thing: ThingListItem]
  hold: [event: PointerEvent, thing: ThingListItem]
  release: []
  addInside: [place: ThingRef]
}>()
const router = useRouter()
const KEPT: ThingStatus[] = ['owned', 'wanted']
/** Below this many levels a Thing's contents are its own page's. */
const MAX_LEVEL = 6

const forest = computed(() => (props.roots ? listForest(props.matches) : treeForest(props.matches)))
// A top-level row of a hand-picked list: one of its Things, with the list's
// buttons and the list's place for it.
const indexOf = computed(() => new Map(props.matches.map((thing, index) => [thing.id, index])))
const listRow = (row: TreeRow): row is NodeRow & { item: ThingListItem } =>
  props.roots && row.kind === 'node' && row.level === 0 && !!row.item
const attrsOf = (row: TreeRow) =>
  listRow(row) && props.rowAttrs
    ? props.rowAttrs(row.item, indexOf.value.get(row.item.id) ?? 0)
    : {}
const placeInfo = computed(() => new Map(props.places.map((place) => [place.id, place])))
// Chains of places folded into one row ("Office › Rack") and unfolded by hand.
const unfolded = reactive(new Set<string>())
// What is open: every node (`open`, a search's first look and Open all's)
// or none (Close all's; a hand-picked list's, whose Things open one by one),
// but those opened or closed by hand since (`toggled`).
const mode = ref<'open' | 'closed'>(props.roots ? 'closed' : 'open')
const toggled = reactive(new Map<string, boolean>())
// Everything inside, asked for: the node's contents load and show with its branch.
const everything = reactive(new Set<string>())
interface Contents {
  state: 'loading' | 'done' | 'failed'
  items: ThingListItem[]
  total: number
  /** The first of them came; more of each is on the way, with others like it. */
  again?: boolean
  /** Where the next page starts: it holds more than a page, the rest loads as its end nears. */
  next?: string | null
  /** The next page is loading. */
  loadingMore?: boolean
  /** The next page failed: its row says so, and a click tries it again. */
  moreFailed?: boolean
}
const contents = reactive(new Map<string, Contents>())
// Every Thing a loaded level brought, by id: a node's own data where the matches had none.
const known = computed(() => {
  const map = new Map<string, ThingListItem>()
  for (const one of contents.values()) for (const item of one.items) map.set(item.id, item)
  return map
})

// The nodes opened at once (Open all, `*`, the open ones of a tree with no
// search) load together: one request for up to this many, as `GET
// /things/children` takes them, as many of each as it lists in all shared
// among them, at most a page's worth. The few that hold more come again
// together, a page of each; past a page, the rest loads a page at a time as
// the node's end nears the screen (`loadMore`), not all at once.
const CONTENTS_BATCH = 100
const CONTENTS_ALL = 2000
const CONTENTS_PAGE = 200
let queued: string[] = []
function load(id: string) {
  if (contents.get(id)?.state === 'done' || contents.get(id)?.state === 'loading') return
  contents.set(id, { state: 'loading', items: [], total: 0 })
  queued.push(id)
  if (queued.length === 1) queueMicrotask(loadQueued)
}
function loadQueued() {
  const ids = queued
  queued = []
  for (let at = 0; at < ids.length; at += CONTENTS_BATCH) {
    void loadSome(ids.slice(at, at + CONTENTS_BATCH))
  }
}
// The contents in the page's order (`order`, its `sort:` terms); its
// cursors go on in it. Another order asks again for what came (below).
const pageOf = (id: string, cursor?: string) =>
  api.listThings({
    q: props.order || undefined,
    parent_id: id,
    status: KEPT,
    sort: 'name',
    direction: 'asc',
    limit: CONTENTS_PAGE,
    cursor,
  })
const sortedAs = (items: readonly ThingListItem[]) =>
  contentsOrder(items, props.slotOrder, { byName: !props.order })
// Which order the contents were asked in: an answer for one the page has left is not drawn.
let asked = 0
async function loadSome(ids: string[]) {
  const limit = Math.min(CONTENTS_PAGE, Math.floor(CONTENTS_ALL / ids.length))
  const at = asked
  try {
    const q = props.order || undefined
    const pages =
      ids.length === 1
        ? [{ parent_id: ids[0] as string, ...(await pageOf(ids[0] as string)) }]
        : (await api.listChildren({ parent_id: ids, q, status: KEPT, limit })).parents
    if (at !== asked) return
    const byParent = new Map(pages.map((page) => [page.parent_id, page]))
    const again: string[] = []
    for (const id of ids) {
      const page = byParent.get(id)
      if (!page) {
        contents.set(id, { state: 'failed', items: [], total: 0 })
        continue
      }
      const more = page.has_more && !!page.next_cursor
      const short = more && limit < CONTENTS_PAGE
      if (short) again.push(id)
      // Asked again: what is drawn stays until as much of it is here.
      if (more && page.items.length < (atLeast.get(id) ?? 0)) {
        if (!short) void refill(id, page.items, page.next_cursor as string)
        continue
      }
      atLeast.delete(id)
      contents.set(id, {
        state: 'done',
        items: sortedAs(page.items),
        total: page.total,
        again: short,
        next: more && !short ? page.next_cursor : null,
      })
    }
    const each = Math.floor(CONTENTS_ALL / CONTENTS_PAGE)
    for (let at = 0; at < again.length; at += each) void loadSome(again.slice(at, at + each))
  } catch {
    if (at !== asked) return
    for (const id of ids) contents.set(id, { state: 'failed', items: [], total: 0 })
  }
}
// A node's next page, after what came. It stops at a page that brings
// nothing new or goes on from where it was, whatever the answer says.
async function loadMore(id: string) {
  const had = contents.get(id)
  if (had?.state !== 'done' || !had.next || had.loadingMore) return
  const cursor = had.next
  const at = asked
  contents.set(id, { ...had, loadingMore: true, moreFailed: false })
  try {
    const page = await pageOf(id, cursor)
    if (at !== asked) return
    const now = contents.get(id) ?? had
    const seen = new Set(now.items.map((item) => item.id))
    const fresh = page.items.filter((item) => !seen.has(item.id))
    const items = [...now.items, ...fresh]
    const on =
      page.has_more && fresh.length > 0 && items.length < page.total && page.next_cursor !== cursor
    contents.set(id, {
      state: 'done',
      items: sortedAs(items),
      total: page.total,
      next: on ? page.next_cursor : null,
    })
  } catch {
    if (at !== asked) return
    contents.set(id, { ...(contents.get(id) ?? had), loadingMore: false, moreFailed: true })
  }
}
// The Things changed (`revision`): what is drawn of the open nodes' contents
// is asked for again, a request's worth of nodes at a time, and stays drawn
// until its answer, as long as it was: nothing closes and the page keeps its
// place. The rest of what came is let go, and loads as it is opened.
const outdated = new Set<string>()
// How many of a node's contents were drawn when they were asked for again.
const atLeast = new Map<string, number>()
// The open nodes that show all they hold, as last drawn.
let openNow: string[] = []
let refreshing = -1
function outdate() {
  asked++
  const shown = new Set(openNow)
  atLeast.clear()
  for (const [id, one] of [...contents]) {
    if (queued.includes(id)) continue
    if (one.state === 'done' && shown.has(id)) {
      contents.set(id, { ...one, again: true, next: null, loadingMore: false })
      outdated.add(id)
    } else contents.delete(id)
  }
}
async function refreshOpen() {
  if (refreshing === asked) return
  const at = asked
  refreshing = at
  while (at === asked) {
    const ids = openNow.filter((id) => outdated.has(id)).slice(0, CONTENTS_BATCH)
    if (!ids.length) break
    for (const id of ids) {
      outdated.delete(id)
      atLeast.set(id, contents.get(id)?.items.length ?? 0)
    }
    await loadSome(ids)
    // What it brought may close a node, or take it away.
    await nextTick()
  }
  if (refreshing === at) refreshing = -1
}
// More than a page of it was drawn: the pages after the first, up to as many.
async function refill(id: string, first: ThingListItem[], after: string) {
  const at = asked
  const items = [...first]
  let next: string | null = after
  let total = first.length
  try {
    while (next && items.length < (atLeast.get(id) ?? 0)) {
      const page = await pageOf(id, next)
      if (at !== asked) return
      items.push(...page.items)
      total = page.total
      next = page.has_more && page.items.length ? (page.next_cursor ?? null) : null
    }
    contents.set(id, { state: 'done', items: sortedAs(items), total, next })
  } catch {
    if (at !== asked) return
    contents.set(id, { state: 'failed', items: [], total: 0 })
  }
  atLeast.delete(id)
}
onBeforeUnmount(() => {
  asked++
})

// The kit's auto-load over a node's next pages, one per node, kept.
const pagers = new Map<string, PageAutoLoadPager>()
function pagerOf(id: string): PageAutoLoadPager {
  let one = pagers.get(id)
  if (!one) {
    one = {
      hasMore: () => !!contents.get(id)?.next,
      canAppend: () => !!contents.get(id)?.next && !contents.get(id)?.loadingMore,
      loadingMore: () => !!contents.get(id)?.loadingMore,
      loadMoreError: () => (contents.get(id)?.moreFailed ? 'Could not be loaded' : null),
      append: () => loadMore(id),
    }
    pagers.set(id, one)
  }
  return one
}

// Another order: what came is asked for again in it, together as it came,
// and shows as it is until the answer, "Loading…" where more follows; an
// answer in the order left is not drawn. What failed stays so, to try again.
watch(
  () => props.order,
  () => {
    asked++
    outdated.clear()
    atLeast.clear()
    const again = [...contents.keys()].filter(
      (id) => contents.get(id)?.state !== 'failed' && !queued.includes(id),
    )
    for (const id of again) {
      const one = contents.get(id) as Contents
      if (one.state === 'done') {
        contents.set(id, { ...one, again: true, next: null, loadingMore: false })
      }
    }
    for (let at = 0; at < again.length; at += CONTENTS_BATCH) {
      void loadSome(again.slice(at, at + CONTENTS_BATCH))
    }
  },
)

// A page more of matches adds to the tree and moves nothing already drawn:
// each row drawn keeps its parent, its level, its fold and its place among
// its siblings. What came is drawn where it belongs, after what was there.
// Any other list (a new search, the same one again after a change) draws
// the tree anew: the page says which lists are a page more (`appended`), as
// its pager made them. What is open stays through a page more and through
// the same search in another order (`search` as it was), drawn in its order;
// another search shows every level open, with nothing toggled by hand.
interface Held {
  /** The row's chain, folded places first: the row id last. */
  chain: string[]
  /** Its place in the rows drawn. */
  order: number
}
const held = reactive(new Map<string, Held>())
let drawn: string[][] = []
let listed = props.search
// A list drawn anew is in, not yet drawn: with a `revision` later than the
// one drawn last, what was loaded before it is out of date.
let anew = false
let revised = props.revision
watch(
  () => props.matches,
  (now) => {
    if (!props.appended(now)) {
      held.clear()
      anew = true
      const another = props.search !== undefined && props.search !== listed
      listed = props.search
      if (another) {
        mode.value = 'open'
        toggled.clear()
      }
      return
    }
    drawn.forEach((chain, order) => {
      held.set(chain[chain.length - 1] as string, { chain, order })
    })
  },
  { flush: 'sync' },
)

interface NodeRow {
  kind: 'node'
  key: string
  node: TreeNode
  /** The places folded into this row before its own, top first. */
  lead: TreeNode[]
  /** The ids this row draws, its own last: its lead but what it shares with a fold beside it. */
  fold: string[]
  item: ThingListItem | null
  level: number
  parent: string | null
  expandable: boolean
  open: boolean
  count: number | null
  slot: string
  posinset: number
  setsize: number
}
interface MoreRow {
  kind: 'more' | 'loading' | 'failed' | 'deeper' | 'next'
  key: string
  owner: string
  level: number
  parent: string
  label: string
  posinset: number
  setsize: number
}
type TreeRow = NodeRow | MoreRow

function plain(item: ThingListItem): TreeNode {
  return {
    id: item.id,
    name: item.name,
    gone: item.status === 'gone',
    thing: item,
    match: false,
    branch: [],
  }
}

// A node on the way to the matches, not one itself: opened, it shows the
// matches it leads to, while a search narrows what is shown.
const context = (node: TreeNode) =>
  !node.match && node.branch.length > 0 && forest.value.nodes.get(node.id) === node
// Whether an open node shows all it holds: with no search, every one; asked
// for ("Show everything inside", a match opened); while every level is open
// (a search's first look, Open all), all but the Things on the way to the
// matches.
const wants = (node: TreeNode) =>
  props.browse || everything.has(node.id) || (mode.value === 'open' && !context(node))

const rows = computed<TreeRow[]>(() => {
  const out: TreeRow[] = []
  const { nodes } = forest.value
  // What its Inside lists: gone Things left out, as a level opened loads them.
  const countOf = (id: string, item = nodes.get(id)?.thing ?? known.value.get(id) ?? null) =>
    item?.inside_count ?? placeInfo.value.get(id)?.inside_count ?? null
  const keep = (id: string) => props.browse || everything.has(id) || unfolded.has(id)
  // The rows drawn before a page more, by the first id each draws.
  const heldBy = new Map([...held.values()].map((one) => [one.chain[0] as string, one]))
  // A fold drawn stays while it still leads where it did, through places no
  // page has made matches and the user has not unfolded.
  const heldFold = (first: string) => {
    const was = heldBy.get(first)?.chain
    const holds = was?.every(
      (id, at) =>
        at === was.length - 1 ||
        (!nodes.get(id)?.match &&
          !everything.has(id) &&
          !unfolded.has(id) &&
          !!nodes.get(id)?.branch.includes(was[at + 1] as string)),
    )
    return holds ? was : undefined
  }
  // The chains to draw from `first`: its fold, and beside a fold drawn
  // before, a row for each Thing a page more brought into one of its places,
  // named from the fold's top down to it ("Office › lamp" beside "Office › Rack").
  const chainsFrom = (first: string): { chain: string[]; own: string[] }[] => {
    const was = heldFold(first)
    if (!was) {
      const chain = foldedChain(nodes, first, keep)
      return [{ chain, own: chain }]
    }
    const out = [{ chain: was, own: was }]
    for (let at = was.length - 2; at >= 0; at--) {
      const lead = was.slice(0, at + 1)
      const inside = (nodes.get(was[at] as string) as TreeNode).branch
      for (const other of drawnFirst(branchOrder(inside))) {
        if (other === was[at + 1]) continue
        for (const one of chainsFrom(other))
          out.push({ chain: [...lead, ...one.chain], own: one.own })
      }
    }
    return out
  }
  // Siblings drawn before keep their order, ahead of the ones a page more brought.
  const drawnFirst = (ids: string[]) => {
    const at = (id: string) => {
      const one = heldBy.get(id)
      return one ? one.order : Number.POSITIVE_INFINITY
    }
    return ids
      .map((id, index) => ({ id, index, at: at(id) }))
      .sort((a, b) => (a.at === b.at ? a.index - b.index : a.at - b.at))
      .map((one) => one.id)
  }
  // Each node is one row: a key, a focus and a place in the keys' walk.
  const shown = new Set<string>()
  const walk = (ids: string[], level: number, parent: string | null, extra: MoreRow[]) => {
    const entries = drawnFirst(ids).flatMap((first) =>
      chainsFrom(first).flatMap(({ chain, own }) => {
        const id = chain[chain.length - 1] as string
        const item = nodes.get(id)?.thing ?? known.value.get(id) ?? null
        const node = nodes.get(id) ?? (item ? plain(item) : null)
        if (!node || own.some((one) => shown.has(one))) return []
        // A list's Thing inside another of its Things is a row of the list, in its place there.
        if (props.roots && level > 0 && node.match) return []
        const lead = chain.slice(0, -1).map((one) => nodes.get(one) as TreeNode)
        return [{ own, id, item, node, lead }]
      }),
    )
    const setsize = entries.length + extra.length
    entries.forEach(({ own, id, item, node, lead }, index) => {
      if (own.some((one) => shown.has(one))) return
      for (const one of own) shown.add(one)
      const count = countOf(id, item)
      const leads = node.branch.length > 0
      const deep = level >= MAX_LEVEL
      const expandable = leads || (!deep && (count ?? 0) > 0)
      const open = expandable && (toggled.get(id) ?? mode.value === 'open')
      const slotId = item?.slot_field_id
      const row: NodeRow = {
        kind: 'node',
        key: id,
        node,
        lead,
        fold: own,
        item,
        level,
        parent,
        expandable,
        open,
        count,
        slot: slotId ? (props.slotNames.get(slotId) ?? '') : '',
        posinset: index + 1,
        setsize,
      }
      out.push(row)
      if (open) walk(...childrenOf(row))
      if (!expandable && deep && (count ?? 0) > 0) {
        out.push({
          kind: 'deeper',
          key: `deeper:${id}`,
          owner: id,
          level: level + 1,
          parent: id,
          label: 'Open it to see inside',
          posinset: 1,
          setsize: 1,
        })
      }
    })
    out.push(
      ...extra.map((one, index) => ({ ...one, posinset: entries.length + index + 1, setsize })),
    )
  }
  // A node's children: its branch, or all it holds once loaded (the branch's
  // ones in their place), and a row for what is not shown yet.
  const childrenOf = (row: NodeRow): [string[], number, string, MoreRow[]] => {
    const id = row.node.id
    const level = row.level + 1
    const extra = (kind: MoreRow['kind'], label: string): MoreRow => ({
      kind,
      key: `${kind}:${id}`,
      owner: id,
      level,
      parent: id,
      label,
      posinset: 0,
      setsize: 0,
    })
    const loaded = contents.get(id)
    const branch = branchOrder(row.node.branch)
    if (!wants(row.node)) {
      // The count leaves gone Things out: so do the ones it is set against.
      const kept = row.node.branch.filter((one) => !nodes.get(one)?.gone)
      const hidden = row.count === null ? null : row.count - kept.length
      const more =
        hidden === null
          ? [extra('more', 'Show everything inside')]
          : hidden > 0
            ? [
                extra(
                  'more',
                  !row.node.branch.length
                    ? `Show ${hidden} inside`
                    : props.partial
                      ? `+${hidden} more inside`
                      : `+${hidden} not matching`,
                ),
              ]
            : []
      return [branch, level, id, more]
    }
    // Nothing kept inside: nothing to load.
    if (row.count === 0 && !loaded) return [branch, level, id, []]
    if (!loaded || loaded.state === 'loading') {
      return [branch, level, id, [extra('loading', 'Loading…')]]
    }
    if (loaded.state === 'failed') {
      return [branch, level, id, [extra('failed', 'Could not be loaded · Try again')]]
    }
    const ids = loaded.items.map((item) => item.id)
    const listed = new Set(ids)
    // The branch's ones not loaded yet, in their place after: the gone ones are not in the total.
    let ahead = 0
    for (const one of row.node.branch) {
      if (listed.has(one)) continue
      ids.push(one)
      if (!nodes.get(one)?.gone) ahead++
    }
    const rest = loaded.total - loaded.items.length - ahead
    const after =
      rest <= 0
        ? []
        : loaded.again
          ? [extra('loading', 'Loading…')]
          : loaded.next
            ? [
                extra(
                  'next',
                  loaded.loadingMore
                    ? 'Loading…'
                    : loaded.moreFailed
                      ? 'Could not be loaded · Try again'
                      : `Show ${rest} more`,
                ),
              ]
            : [extra('deeper', `${rest} more · open it to see all`)]
    return [ids, level, id, after]
  }
  // The branch as contents are ordered: what fills a slot first, then the rest.
  const branchOrder = (ids: string[]) => {
    const rank = (id: string) => {
      const item = nodes.get(id)?.thing
      if (!item) return 1000
      return item.slot_field_id ? (props.slotOrder.get(item.slot_field_id) ?? 0) : 1000
    }
    return ids
      .map((id, index) => ({ id, index }))
      .sort((a, b) => rank(a.id) - rank(b.id) || a.index - b.index)
      .map((one) => one.id)
  }
  walk(forest.value.roots, 0, null, [])
  return out
})

const selecting = computed(() => props.picked !== undefined)

function setOpen(row: NodeRow, open: boolean) {
  toggled.set(row.node.id, open)
  // A leaf match opened shows its contents; a branch shows its branch first.
  if (open && !row.node.branch.length) showEverything(row.node.id)
}
function showEverything(id: string) {
  everything.add(id)
  load(id)
}
// Open all: every node opens, a level after another down to what holds
// nothing, each level's contents loading together; each match and what is
// inside it shows all it holds. Close all: every node closes. All are open
// when no node drawn is closed or shows less than Open all would.
const openable = computed(() =>
  rows.value.filter((row): row is NodeRow => row.kind === 'node' && row.expandable),
)
const allOpen = computed(
  () =>
    openable.value.length > 0 &&
    openable.value.every((row) => row.open && (wants(row.node) || context(row.node))),
)
function openAll() {
  toggled.clear()
  mode.value = 'open'
}
function closeAll() {
  toggled.clear()
  mode.value = 'closed'
}
defineExpose({
  openAll,
  closeAll,
  allOpen,
  canOpenAll: computed(() => openable.value.length > 0),
})
function activate(row: TreeRow, event: MouseEvent | KeyboardEvent) {
  if (row.kind === 'next') {
    void loadMore(row.owner)
    return
  }
  if (row.kind === 'more' || row.kind === 'failed') {
    if (row.kind === 'failed') contents.delete(row.owner)
    showEverything(row.owner)
    return
  }
  if (row.kind === 'loading') return
  const id = row.kind === 'node' ? row.node.id : row.owner
  if (row.kind === 'node' && row.node.match && row.item && props.pickable) {
    emit('press', event, row.item)
    return
  }
  // A context node while selecting: it is not one to pick, it opens.
  if (row.kind === 'node' && selecting.value && row.expandable) {
    setOpen(row, !row.open)
    return
  }
  void router.push(`/things/${id}`)
}

// The keys of a tree (APG), the kit's over every list (`useListKeys`,
// `layout: 'tree'`): one row in the Tab order, Up and Down walk the rows
// shown, Right opens or goes in, Left closes or goes up, Home and End, Page
// Up and Down; from anywhere on the Things page too (`keys.page`). Here:
// Enter opens the Thing (or picks a match while selecting); Space picks a
// match (the page's `keys.toggle`, entering selection), or opens a node; *
// opens a row's siblings.
const list = ref<HTMLElement>()
const rowKeys = useListKeys(list, {
  selecting: () => selecting.value,
  ...props.keys,
  items: '.t-tree__row',
  layout: 'tree',
  expand: (item, open) => {
    const row = rows.value.find((one) => one.key === item.dataset.key)
    if (row?.kind === 'node' && row.expandable) setOpen(row, open)
  },
})
watch(
  rows,
  (now) => {
    drawn = now.flatMap((row) => (row.kind === 'node' ? [row.fold] : []))
    // What the open nodes showing all they hold have not loaded yet:
    // together. Loaded, not asked for: a search after it narrows them again.
    if (anew && revised !== props.revision) {
      revised = props.revision
      outdate()
    }
    anew = false
    openNow = []
    for (const row of now) {
      if (row.kind !== 'node' || !row.open || row.count === 0) continue
      if (!wants(row.node)) continue
      openNow.push(row.node.id)
      if (!contents.has(row.node.id)) load(row.node.id)
    }
    if (outdated.size) void refreshOpen()
  },
  { immediate: true },
)
// The tree is one Tab stop, and the buttons at the end of the row the keys
// stand on the next ones: those of the other rows are reached through their
// row, not one Tab after another down the whole tree. A menu's own items and
// the pointer are left alone.
function keepStops() {
  for (const button of list.value?.querySelectorAll<HTMLElement>('.t-tree__end button') ?? []) {
    const row = button.closest<HTMLElement>('.t-tree__row')
    if (row?.contains(button.closest('[popover], [role="menu"], dialog'))) continue
    button.tabIndex = row?.dataset.key === rowKeys.active.value ? 0 : -1
  }
}
onMounted(keepStops)
onUpdated(keepStops)
watch(rowKeys.active, keepStops, { flush: 'post' })
async function focusRow(key: string) {
  await nextTick()
  rowKeys.focus(key)
}
function onKey(event: KeyboardEvent, row: TreeRow) {
  const all = rows.value
  switch (event.key) {
    case '*':
      // The row's siblings, each opened, their contents loading together.
      for (const one of all) {
        if (one.kind === 'node' && one.parent === row.parent && one.expandable && !one.open) {
          setOpen(one, true)
        }
      }
      break
    case 'Enter':
      activate(row, event)
      break
    case ' ':
      // A match the page picks: the list's keys (`keys.toggle`) do.
      if (row.kind === 'node' && row.node.match && row.item && props.pickable && props.keys?.toggle)
        return
      if (row.kind === 'node' && row.node.match && row.item && selecting.value) {
        emit('press', event, row.item)
      } else if (row.kind === 'node' && row.expandable) setOpen(row, !row.open)
      else activate(row, event)
      break
    default:
      return
  }
  event.preventDefault()
}
function onPointerDown(event: PointerEvent, row: TreeRow) {
  if (row.kind === 'node' && row.node.match && row.item && props.pickable) {
    emit('hold', event, row.item)
  }
}
const sub = (row: NodeRow) =>
  row.item && !row.slot ? props.sorted(row.item) || thingSubtitle(row.item) : ''
const figureOf = (row: NodeRow) => (row.node.match && row.item ? props.figure(row.item) : '')
const fullName = (row: NodeRow) => [...row.lead, row.node].map((one) => one.name).join(' › ')
const countText = (row: NodeRow) => (row.count ? `${row.count} inside` : '')
// A folded row names its whole chain, so a screen reader hears what the eye
// reads cut short; the count after it, as a row's text would say it.
const rowLabel = (row: NodeRow) =>
  row.lead.length ? [fullName(row), countText(row)].filter(Boolean).join(', ') : undefined

// The menu of a row that holds Things: Add inside; a folded row's Things
// before its own, to open one, or to show the chain a level each.
const hasMenu = (row: NodeRow) =>
  row.lead.length > 0 || (props.canAdd && (!!row.count || row.node.branch.length > 0))
function menuFor(row: NodeRow): ActionMenuOption[] {
  return [
    ...(props.canAdd ? [{ key: 'add', label: `Add inside ${row.node.name}` }] : []),
    ...row.lead.map((one) => ({ key: `open:${one.id}`, label: `Open ${one.name}` })),
    ...(row.lead.length ? [{ key: 'unfold', label: 'Show each level' }] : []),
  ]
}
function onMenu(row: NodeRow, key: string | number) {
  const picked = String(key)
  if (picked === 'add') {
    emit('addInside', { id: row.node.id, name: row.node.name })
  } else if (picked === 'unfold') {
    for (const one of row.lead) unfolded.add(one.id)
    void focusRow(row.lead[0]?.id ?? row.key)
  } else if (picked.startsWith('open:')) {
    void router.push(`/things/${picked.slice(5)}`)
  }
}
</script>

<template>
  <ul
    ref="list"
    role="tree"
    class="t-tree"
    :class="{ 't-tree--list': roots }"
    :aria-label="label"
    :style="endWidth ? { '--t-tree-end': endWidth } : undefined"
    :aria-multiselectable="selecting || undefined"
  >
    <li
      v-for="row in rows"
      :key="row.key"
      v-bind="attrsOf(row)"
      :data-key="row.key"
      role="treeitem"
      :aria-level="row.level + 1"
      :aria-posinset="row.posinset"
      :aria-setsize="row.setsize"
      :aria-expanded="row.kind === 'node' && row.expandable ? row.open : undefined"
      :aria-selected="
        row.kind === 'node' && selecting && row.node.match
          ? !!picked?.has(row.node.id)
          : undefined
      "
      :aria-label="row.kind === 'node' ? rowLabel(row) : undefined"
      class="t-tree__row"
      :class="[
        `t-tree__row--${row.kind}`,
        row.kind === 'node' &&
          (row.node.match ? 't-tree__row--match' : row.node.branch.length ? 't-tree__row--context' : ''),
        row.kind === 'node' && row.node.gone && 't-tree__row--gone',
      ]"
      :style="{ '--level': row.level }"
      @click="activate(row, $event)"
      @keydown="onKey($event, row)"
      @pointerdown="onPointerDown($event, row)"
      @pointerup="emit('release')"
      @pointerleave="emit('release')"
      @pointercancel="emit('release')"
    >
      <span class="t-tree__guides" aria-hidden="true" />
      <template v-if="row.kind === 'node'">
        <button
          v-if="row.expandable"
          type="button"
          class="t-tree__chevron"
          tabindex="-1"
          aria-hidden="true"
          @click.stop="setOpen(row, !row.open)"
        >
          <Icon name="forward" :size="16" />
        </button>
        <span v-else class="t-tree__chevron" aria-hidden="true" />
        <span class="t-tree__thumb">
          <ThingThumb
            :name="row.node.name"
            :cover="row.item?.cover ?? null"
            :size="row.node.match ? 32 : 26"
            :dim="row.node.gone"
          />
        </span>
        <span class="t-tree__text">
          <span class="t-tree__name" :title="fullName(row)">
            <span v-if="row.slot" class="t-tree__slot">{{ row.slot }}</span>
            <span v-if="row.lead.length" class="t-tree__lead">{{
              row.lead.map((one) => one.name).join(' › ')
            }}</span><span v-if="row.lead.length" class="t-tree__sep" aria-hidden="true">›</span>
            <span class="t-tree__label">{{ row.node.name }}</span>
            <ToneChip v-if="row.node.gone" tone="neutral" compact class="t-tree__gone">{{
              ' gone'
            }}</ToneChip>
          </span>
          <span v-if="listRow(row)" class="t-tree__sub t-tree__where">
            <ToneChip v-if="flag(row.item)" tone="warning" compact>{{ flag(row.item) }}</ToneChip>
            <ThingPath v-if="row.item.path.length && !sorted(row.item)" :path="row.item.path" />
            <template v-else-if="sub(row)">{{ sub(row) }}</template>
          </span>
          <span v-else-if="row.node.match && sub(row)" class="t-tree__sub">{{ sub(row) }}</span>
          <span
            v-if="listRow(row) && note(row.item)"
            class="t-tree__note"
            :title="note(row.item)"
            >{{
              note(row.item)
            }}</span
          >
        </span>
        <span
          v-if="figureOf(row)"
          class="t-tree__count t-tree__figure t-mono"
          :title="figureOf(row)"
          >{{
            figureOf(row)
          }}</span
        >
        <span v-else-if="row.count" class="t-tree__count t-mono"
          >{{ row.count }}<span class="t-tree__count-word"> inside</span></span
        >
        <!-- The row's end: a place's menu, or the pick while selecting; as
             wide on every row, so the counts before it stand in one column. -->
        <span class="t-tree__end">
          <span
            v-if="listRow(row) && slots.actions"
            class="t-tree__actions"
            @click.stop
            @keydown.stop
          >
            <slot name="actions" :thing="row.item" :index="indexOf.get(row.item.id) ?? 0" />
          </span>
          <span
            v-else-if="hasMenu(row) && !selecting"
            class="t-tree__menu"
            @click.stop
            @keydown.stop
            @pointerdown.stop
          >
            <ActionMenu
              :options="menuFor(row)"
              :aria-label="`${fullName(row)} actions`"
              variant="quiet"
              size="small"
              @select="(key: string | number) => onMenu(row, key)"
            />
          </span>
          <span
            v-else-if="selecting && row.node.match"
            class="t-tree__pick"
            :class="{ 't-tree__pick--on': picked?.has(row.node.id) }"
            aria-hidden="true"
            ><Icon v-if="picked?.has(row.node.id)" name="done" :size="14" /></span
          >
        </span>
      </template>
      <template v-else>
        <!-- Where its siblings' names start. -->
        <span class="t-tree__chevron" aria-hidden="true" />
        <span class="t-tree__thumb" aria-hidden="true" />
        <ThingTreeMore v-if="row.kind === 'next'" :pager="pagerOf(row.owner)" :label="row.label" />
        <span v-else class="t-tree__more">{{ row.label }}</span>
      </template>
    </li>
  </ul>
</template>

<style scoped>
.t-tree {
  --t-tree-step: 22px;
  /* The thumb's column (a match's thumb; a quieter one sits in its middle),
     and the row's end: as wide as a place's menu button. */
  --t-tree-thumb: 32px;
  --t-tree-end: 28px;
  margin: 0;
  padding: calc(var(--ik-card-step) / 2) 0;
  list-style: none;
}
.t-tree__row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 4px 12px 4px 8px;
  outline: none;
  cursor: pointer;
}
@media (hover: hover) {
  .t-tree__row:hover {
    background: var(--color-surface-2);
  }
}
.t-tree__row:focus-visible {
  box-shadow: inset 0 0 0 2px var(--color-brand);
}
/* The indent: a guide line per level, at the middle of the chevron above. */
.t-tree__guides {
  flex: none;
  align-self: stretch;
  width: calc(var(--level) * var(--t-tree-step));
  margin: -4px 0;
  background: repeating-linear-gradient(
    to right,
    transparent 0 11px,
    var(--color-border-strong, var(--color-border)) 11px 12px,
    transparent 12px var(--t-tree-step)
  );
}
.t-tree__chevron {
  display: inline-grid;
  flex: none;
  place-items: center;
  width: 22px;
  height: 22px;
  margin-right: -2px;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--color-text-muted);
  cursor: pointer;
}
button.t-tree__chevron:hover {
  background: var(--color-surface-inset, var(--color-surface-2));
  color: var(--color-text-strong);
}
.t-tree__chevron :deep(svg) {
  transition: rotate 120ms ease;
}
.t-tree__row[aria-expanded='true'] > .t-tree__chevron :deep(svg) {
  rotate: 90deg;
}
.t-tree__thumb {
  display: inline-grid;
  flex: none;
  place-items: center;
  width: var(--t-tree-thumb);
}
.t-tree__end {
  display: inline-grid;
  flex: none;
  place-items: center;
  width: var(--t-tree-end);
  margin: -4px 0;
}
/* A list's buttons at the end of its Thing's row: right-aligned in the
   column every row keeps for them. */
.t-tree__actions {
  display: inline-flex;
  align-items: center;
  justify-self: end;
  gap: 2px;
}
/* Where a list's Thing lives, and its flag, on the line under its name. */
.t-tree__where {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
/* A list's note on its Thing: a line of its own, cut short, the whole in its title. */
.t-tree__note {
  display: -webkit-box;
  min-width: 0;
  margin-top: 2px;
  overflow: hidden;
  color: var(--color-text);
  font-size: 13px;
  line-height: 1.35;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.t-tree__text {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  min-width: 0;
}
.t-tree__name {
  display: flex;
  align-items: baseline;
  gap: 6px;
  min-width: 0;
  color: var(--color-text);
  font-size: 14px;
}
.t-tree__label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* A folded chain: the places before the row's own muted, and cut short first,
   so the last one keeps its name; the whole chain in the title. */
.t-tree__lead {
  flex: 0 1000 auto;
  min-width: 3ch;
  overflow: hidden;
  color: var(--color-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-tree__sep {
  flex: none;
  margin-left: -2px;
  color: var(--color-text-muted);
}
.t-tree__label {
  flex: 0 1 auto;
}
.t-tree__figure {
  max-width: 40%;
  overflow: hidden;
  color: var(--color-text-strong);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-tree__gone {
  flex: none;
  align-self: center;
}
.t-tree__row--gone .t-tree__label {
  color: var(--color-text-muted);
}
.t-tree__menu {
  display: inline-flex;
}
.t-tree__slot {
  flex: none;
  min-width: 34px;
  padding: 0 5px;
  border-radius: 4px;
  background: var(--color-surface-2);
  color: var(--color-text-muted);
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 11px;
  line-height: 18px;
  text-align: center;
}
.t-tree__sub {
  min-width: 0;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-tree__count {
  flex: none;
  color: var(--color-text-muted);
  font-size: 12px;
}
/* A match: its name strong, a bar of the brand at its start. Context (the
   places and Things on the way to one): quiet. Contents: the body text. */
.t-tree__row--match {
  position: relative;
  min-height: 48px;
}
.t-tree__row--match::before {
  position: absolute;
  top: 8px;
  bottom: 8px;
  left: 0;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--color-brand);
  content: '';
}
.t-tree__row--match .t-tree__name {
  color: var(--color-text-strong);
  font-weight: 600;
  font-size: 15px;
}
.t-tree__row--context .t-tree__name {
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-tree__row--context .t-tree__thumb {
  opacity: 0.7;
}
.t-tree__more {
  color: var(--color-text-muted);
  font-size: 13px;
  text-decoration: underline dotted;
  text-underline-offset: 0.2em;
}
.t-tree__row--loading .t-tree__more {
  text-decoration: none;
}
.t-tree__row--failed .t-tree__more {
  color: var(--color-error, var(--color-danger));
}
.t-tree__pick {
  display: inline-grid;
  flex: none;
  place-items: center;
  width: 20px;
  height: 20px;
  border: 1.5px solid var(--color-border-strong, var(--color-border));
  border-radius: 50%;
}
.t-tree__pick--on {
  border-color: var(--color-brand);
  background: var(--color-brand);
  color: var(--color-brand-fg, #fff);
}
@media (max-width: 767px) {
  .t-tree {
    --t-tree-step: 16px;
  }
  .t-tree__guides {
    background: repeating-linear-gradient(
      to right,
      transparent 0 10px,
      var(--color-border-strong, var(--color-border)) 10px 11px,
      transparent 11px var(--t-tree-step)
    );
  }
  .t-tree__row {
    min-height: 44px;
    padding-right: 10px;
    gap: 6px;
  }
  /* A phone's count is the number alone, the name the room. */
  .t-tree__count-word {
    display: none;
  }
}
</style>
