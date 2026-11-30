<script setup lang="ts">
import { computed, useSlots } from 'vue'
import { useRouter } from 'vue-router'
import { Icon, Row, ToneChip } from '@inator/ui-kit/v2'
import type { ThingSummary } from '../api/contracts'
import { useThingDrag } from '../lib/thingDrag'
import { insideText, pathBelow, quantityMark, STATUS_LABELS } from '../lib/things'
import ThingThumb from './ThingThumb.vue'
import ThingPath from './ThingPath.vue'

const props = withDefaults(
  defineProps<{
    thing: ThingSummary
    /** The Thing whose own page lists it: the line says only where it lives below that one. */
    within?: string
    last?: boolean
    /** A warning chip on the second line ("not a Memory module"). */
    flag?: string
    /** At the right edge, in place of how many are inside: what the list is sorted by. */
    figure?: string
    /** On the second line, in place of where it lives: the value the list is sorted by, named. */
    sorted?: string
    /** Nesting depth under a heading row (a slot's things under the slot). */
    indent?: number
    /** Can be dragged into a slot of the page's Thing, or out of one. */
    draggable?: boolean
    /**
     * The Thing's note in a static list: a line of its own under the meta,
     * up to two lines and the whole of it on hover. No line above it: in a
     * row that would read as the line between rows.
     */
    note?: string
    /**
     * One of a list to pick from (the Things page selecting): a ring at the
     * end, a check when picked. Left out, the row is not one to pick.
     */
    selected?: boolean
    /** A press is the page's (`press`), not the way to the Thing's page. */
    pickable?: boolean
    /**
     * A link to the Thing's page rather than a button: a new tab on a middle
     * click, and a finger's long press is the kit's reorder pick-up, which
     * leaves a button inside an item to the button.
     */
    link?: boolean
    /** The thumbnail's size in px (ThingThumb's 36 by default). */
    thumbSize?: number
    /** Without a cover: the initials (the default) or a photo's glyph (ThingThumb). */
    placeholder?: 'initials' | 'photo'
  }>(),
  {
    within: undefined,
    last: false,
    flag: '',
    figure: '',
    sorted: '',
    indent: 0,
    draggable: false,
    note: '',
    selected: undefined,
    pickable: false,
    link: false,
    thumbSize: 36,
    placeholder: 'initials',
  },
)
const emit = defineEmits<{ press: [event: MouseEvent] }>()
// The row's own buttons (a static list's ↑ ↓ ⋮), outside its link, as the kit's Row puts them.
defineSlots<{ actions?: () => unknown }>()
const slots = useSlots()
const router = useRouter()
const drag = useThingDrag()
// A photo dragged out of a row that is not draggable is the browser's own drag, not a Thing's.
function onDragStart(event: DragEvent) {
  if (props.draggable) drag?.start(event, props.thing, event.currentTarget as Element | null)
}
const away = computed(() => props.thing.status !== 'owned')
// Wanted is a wishlist: its chip says so, and only what is gone fades.
const gone = computed(() => props.thing.status === 'gone')
// The second line says where it lives, and only that: a Thing with no place
// has none, never its maker in place of it. The sorted-by value comes first;
// on the page of the place it is in, that place goes without saying.
const path = computed(() => pathBelow(props.thing.path, props.within))
const showsPath = computed(() => !props.sorted && path.value.length > 0)
const metaText = computed(() => props.sorted)
// How many, as its own mark on the line, as a tile has it on its frame.
const quantityText = computed(() =>
  props.thing.quantity > 1 ? quantityMark(props.thing.quantity) : '',
)
const to = computed(() => (props.link && !props.pickable ? `/things/${props.thing.id}` : undefined))
function activate(event: MouseEvent) {
  if (props.pickable) emit('press', event)
  else if (!to.value) void router.push(`/things/${props.thing.id}`)
}
</script>

<template>
  <Row
    class="t-thing-row"
    :indent="indent"
    :to="to"
    :draggable="draggable || undefined"
    @dragstart="onDragStart"
    @dragend="drag?.end()"
    :selected="selected"
    @activate="activate"
  >
    <template #leading>
      <ThingThumb
        :name="thing.name"
        :place="thing.is_place"
        :cover="thing.cover"
        :dim="gone"
        :size="thumbSize"
        :placeholder="placeholder"
        class="t-row__thumb"
      />
    </template>
    <span class="t-line" :class="gone ? 't-muted' : 't-strong'">{{ thing.name }}</span>
    <!-- Always there, empty for a Thing with nothing to say (one directly in
         the page that lists it): every row of a list is as tall as the rest. -->
    <span class="t-meta t-row__meta">
      <ToneChip v-if="away" :tone="thing.status === 'wanted' ? 'warning' : 'neutral'" compact>
        {{ STATUS_LABELS[thing.status].toLowerCase() }}
      </ToneChip>
      <ToneChip v-if="flag" tone="warning" compact>{{ flag }}</ToneChip>
      <span v-if="thing.asset_label" class="t-mono t-dim t-row__asset">{{
        thing.asset_label
      }}</span>
      <ToneChip v-if="thing.quantity === 0" tone="warning" compact title="Quantity: 0">{{
        quantityMark(0)
      }}</ToneChip>
      <span v-if="quantityText" class="t-mono t-dim" :title="`Quantity: ${thing.quantity}`">{{
        quantityText
      }}</span>
      <ThingPath v-if="showsPath" :path="path" />
      <span v-else-if="metaText" class="t-line">{{ metaText }}</span>
    </span>
    <span v-if="note" class="t-row__note" :title="note">{{ note }}</span>
    <template #trailing>
      <span class="t-trail">
        <span v-if="figure" class="t-mono t-strong t-row__trailing t-row__total" :title="figure">{{
          figure
        }}</span>
        <span v-else-if="thing.inside_count" class="t-mono t-muted t-row__trailing">
          {{ insideText(thing.inside_count) }}
        </span>
        <Icon v-if="selected === undefined" name="forward" :size="16" class="t-dim" />
      </span>
    </template>
    <template v-if="slots.actions" #actions><slot name="actions" /></template>
  </Row>
</template>

<style scoped>
/* The second line as tall as a compact chip on it (wanted, a flag), so a row
   with words, a chip or nothing there is the same height. */
.t-row__meta {
  min-height: 20px;
}
/* As on a tile: the list's own word on the Thing, in the body text colour
   and upright, apart from the meta above it. */
.t-row__note {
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
</style>
