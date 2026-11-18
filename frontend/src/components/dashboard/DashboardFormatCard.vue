<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardAction,
  CardContent,
  CardEmpty,
  CardHeader,
  CardRows,
  Icon,
  icons,
  RankedBarRow,
  Row,
  ToneChip,
  requestFailureMessage,
  useToast,
} from '@inator/ui-kit/v2'
import { api } from '../../api/client'
import type { DashboardCardResult, MaintenanceEntry, MaintenanceSeries } from '../../api/contracts'
import { formatMoney } from '../../lib/currency'
import { type Format, thingsLink } from '../../lib/dashboard'
import { dueChip } from '../../lib/maintenance'
import { daysUntil, formatDate, WARRANTY_SOON_DAYS, warrantyState } from '../../lib/things'
import MaintenanceModal from '../MaintenanceModal.vue'
import ThingThumb from '../ThingThumb.vue'
import ThingTile from '../ThingTile.vue'

// A query card in one of the built-in cards' formats, of the Things its
// search finds as the server computed them: photo tiles (Recently added),
// places with what is in them (Places), their warranty's end (Warranties
// ending), their maintenance due with a quick Done (Maintenance due), what
// their classes miss (Needs attention), or the classes they are in
// (Classes). With click-through the header opens the search on the Things
// page. Nothing due, no card, except in Customize, where the slot's bar
// carries the title and the card has no header of its own.
const props = defineProps<{
  title: string
  query: string
  format: Format
  result: DashboardCardResult
  clickThrough?: boolean
  // In the Add card dialog: nothing to open, no Done.
  preview?: boolean
  customizing?: boolean
  // The member may change the workspace's Things: Done, New class.
  canEdit?: boolean
  // The member may change the card: a search that no longer reads offers Edit.
  editable?: boolean
}>()
const emit = defineEmits<{ changed: []; edit: [] }>()

const router = useRouter()
const toast = useToast()
const rows = computed(() => props.result.rows ?? [])
const entries = computed(() => props.result.entries ?? [])
const classes = computed(() => props.result.classes ?? [])
const open = computed(() => Boolean(props.clickThrough && !props.preview))
const live = computed(() => !props.preview && !props.customizing)

function go(path: string) {
  if (!props.preview) void router.push(path)
}

// --- Recently added: an owned Thing's tile says the day it was added.
function addedBadge(iso: string) {
  const day = new Date(iso)
  if (day.toDateString() === new Date().toDateString()) return 'Today'
  return day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}

// --- Warranties ending: days left on the browser's calendar, as the Thing page counts them.
const soonDays = computed(() => props.result.soon_days ?? WARRANTY_SOON_DAYS)
/** The chip of a warranty row: the Thing page's wording, short. */
function warrantyChip(days: number) {
  if (days < 0) return 'expired'
  if (days === 0) return 'today'
  return days === 1 ? '1 day' : `${days} days`
}

// --- Needs attention.
function attentionText(missing: string[]) {
  const [first, ...rest] = missing
  return rest.length ? `${first} +${rest.length} missing` : `${first} missing`
}

/** Beside the title: how many, or what is late. */
const hint = computed(() => {
  const result = props.result
  if (result.error) return ''
  switch (props.format) {
    case 'places': {
      // Every place it found shown, and each at the top level: "3 top level".
      const all = rows.value.length === result.things
      const top = all && rows.value.every((row) => !row.thing.path.length)
      return top ? `${result.things} top level` : `${result.things ?? 0} places`
    }
    case 'warranty': {
      const expired = rows.value.filter(
        (row) => row.thing.warranty_until && daysUntil(row.thing.warranty_until) < 0,
      ).length
      return expired ? `${expired} expired` : ''
    }
    case 'due':
      return result.overdue ? `${result.overdue} overdue` : 'next 30 days'
    case 'missing':
      return String(result.things ?? 0)
    case 'classes':
      return String(result.class_count ?? 0)
    default:
      return ''
  }
})

const empty = computed(() => {
  const result = props.result
  if (result.error === 'query') {
    return `Its search no longer reads (${result.message ?? 'a part of it'}): edit the card to fix it.`
  }
  if (result.error === 'slow') return 'This one took too long: it shows again on the next visit.'
  if (props.format === 'due')
    return entries.value.length ? '' : 'Nothing due: shown once maintenance is.'
  if (props.format === 'classes') {
    return result.class_count
      ? ''
      : 'No classes yet: templates like Server or Phone give things fields and slots.'
  }
  if (rows.value.length) return ''
  if (props.format === 'missing') {
    return result.has_classes
      ? 'Each of its things has what its classes require.'
      : 'Classes say what a thing needs (a Server needs a PSU).'
  }
  return 'Its search finds nothing yet.'
})
// The header's way on: Maintenance due to the Maintenance page (its
// overdue ones when some are), Classes to the classes, the others to their
// search on the Things page; a workspace without a class may add one.
const action = computed(() => {
  if (props.format === 'classes' && !props.result.class_count) {
    return props.canEdit && live.value ? 'new-class' : null
  }
  if (!open.value) return null
  if (props.format === 'due') {
    return {
      label: 'All maintenance',
      to: { path: '/maintenance', query: props.result.overdue ? { due: 'overdue' } : {} },
    }
  }
  if (props.format === 'classes') return { label: 'All classes', to: '/classes' }
  // Warranties ending opens its search in the workspace's window it lists.
  const window = props.result.window
  return {
    label: `Open ${props.title}`,
    to: thingsLink(window ? `${props.query} ${window}`.trim() : props.query),
  }
})
const fixable = computed(() => props.editable && live.value && props.result.error === 'query')

// --- Maintenance due's quick Done: Mark done on today, then the board reads again.
type DueItem = NonNullable<DashboardCardResult['entries']>[number]
const marking = ref<DueItem | null>(null)
const doneOpen = ref(false)
const markingEntry = ref<MaintenanceEntry | null>(null)
const markingSeries = ref<MaintenanceSeries | null>(null)
const reading = ref<string | null>(null)
// Done reads the Thing's own entry and series first: Mark done keeps its notes,
// and a repeating one says where the next one lands. The latest Done wins.
async function markDone(item: DueItem) {
  marking.value = item
  reading.value = item.id
  try {
    const list = await api.maintenance(item.thing.id)
    if (marking.value !== item) return
    const found = list.items.find((entry) => entry.id === item.id)
    // Deleted, or done or skipped elsewhere (another tab, another member).
    if (!found || found.state !== 'planned') {
      toast.error('This entry is no longer planned')
      emit('changed')
      return
    }
    markingEntry.value = found
    markingSeries.value = list.series.find((series) => series.id === found.series_id) ?? null
    doneOpen.value = true
  } catch (error) {
    if (marking.value === item)
      toast.error(requestFailureMessage(error, 'The entry could not be read'))
  } finally {
    if (reading.value === item.id) reading.value = null
  }
}
/** Under a due entry's title: the day, what it will cost, then its Thing (cut first). */
function dueMeta(item: DueItem) {
  const cost = formatMoney(item.cost ?? null, item.currency ?? null)
  return [formatDate(item.scheduled_on), cost, item.thing.name].filter(Boolean).join(' · ')
}
</script>

<template>
  <Card :data-format="format">
    <CardHeader v-if="!customizing" :title="title" :hint="hint">
      <template v-if="format === 'warranty'" #icon><icons.warranty /></template>
      <template v-else-if="format === 'due'" #icon><icons.maintenance /></template>
      <template v-if="action" #actions>
        <CardAction v-if="action === 'new-class'" label="New class" to="/classes/new"
          ><icons.add /></CardAction
        >
        <CardAction v-else :label="action.label" :to="action.to"><icons.next /></CardAction>
      </template>
    </CardHeader>
    <CardEmpty v-if="empty" :interactive="false">{{ empty }}</CardEmpty>
    <CardContent v-if="fixable">
      <Button size="small" @click="emit('edit')">Edit card</Button>
    </CardContent>

    <CardContent
      v-if="format === 'tiles' && rows.length"
      class="t-tiles t-dash__recent"
      :inert="preview || undefined"
    >
      <ThingTile
        v-for="row in rows"
        :key="row.thing.id"
        :thing="row.thing"
        meta="path"
        :badge="row.thing.status === 'owned' ? addedBadge(row.thing.created_at) : ''"
      />
    </CardContent>

    <CardRows v-else-if="format === 'places' && rows.length">
      <Row v-for="row in rows" :key="row.thing.id" @activate="go(`/things/${row.thing.id}`)">
        <template #leading
          ><ThingThumb :name="row.thing.name" :cover="row.thing.cover" place /></template
        >
        <span class="t-line t-strong">{{ row.thing.name }}</span>
        <span class="t-meta">
          <span class="t-line">{{ row.preview?.length ? row.preview.join(' · ') : 'empty' }}</span>
        </span>
        <template #trailing>
          <span class="t-trail">
            <span class="t-mono t-muted t-row__trailing">{{ row.descendants ?? 0 }}</span>
            <Icon name="forward" :size="16" class="t-dim" />
          </span>
        </template>
      </Row>
    </CardRows>

    <CardRows v-else-if="format === 'warranty' && rows.length">
      <Row v-for="row in rows" :key="row.thing.id" @activate="go(`/things/${row.thing.id}`)">
        <template #leading><ThingThumb :name="row.thing.name" :cover="row.thing.cover" /></template>
        <span class="t-line t-strong">{{ row.thing.name }}</span>
        <span class="t-meta">
          <span class="t-line">{{
            row.thing.warranty_until ? `until ${formatDate(row.thing.warranty_until)}` : 'no warranty'
          }}</span>
        </span>
        <template v-if="row.thing.warranty_until" #trailing>
          <ToneChip
            :tone="
              warrantyState(row.thing.warranty_until, undefined, soonDays)?.tone ?? 'neutral'
            "
            compact
          >
            {{ warrantyChip(daysUntil(row.thing.warranty_until)) }}
          </ToneChip>
        </template>
      </Row>
    </CardRows>

    <template v-else-if="format === 'due' && entries.length">
      <CardRows>
        <Row v-for="item in entries" :key="item.id" @activate="go(`/things/${item.thing.id}`)">
          <template #leading
            ><ThingThumb :name="item.thing.name" :cover="item.thing.cover" /></template
          >
          <span class="t-strong t-clamp-2">{{ item.title }}</span>
          <span class="t-meta">
            <span class="t-line">{{ dueMeta(item) }}</span>
          </span>
          <template #trailing>
            <ToneChip :tone="dueChip(item.scheduled_on).tone" compact>
              {{ dueChip(item.scheduled_on).text }}
            </ToneChip>
          </template>
          <template v-if="canEdit && live" #actions>
            <Button size="small" :loading="reading === item.id" @click.stop="markDone(item)"
              >Done</Button
            >
          </template>
        </Row>
      </CardRows>
      <CardContent v-if="(result.due ?? 0) > entries.length">
        <p class="t-empty">
          {{ (result.due ?? 0) - entries.length }}
          more due: see their things.
        </p>
      </CardContent>
      <MaintenanceModal
        v-model:show="doneOpen"
        :thing-id="markingEntry?.thing_id ?? ''"
        :entry="markingEntry"
        :series="markingSeries"
        mode="done"
        @saved="emit('changed')"
      />
    </template>

    <CardRows v-else-if="format === 'missing' && rows.length">
      <Row v-for="row in rows" :key="row.thing.id" @activate="go(`/things/${row.thing.id}`)">
        <span
          class="t-dash__attention"
          :title="`${row.thing.name} · ${attentionText(row.thing.missing_required)}`"
        >
          <span class="t-strong t-dash__attention-name">{{ row.thing.name }}</span>
          <span class="t-dash__attention-missing"
            ><span class="t-dim"> · </span
            ><span class="t-brand">{{ attentionText(row.thing.missing_required) }}</span></span
          >
        </span>
        <template #trailing>
          <Icon name="forward" :size="16" class="t-dim" />
        </template>
      </Row>
    </CardRows>

    <CardContent v-else-if="format === 'classes' && classes.length">
      <RankedBarRow
        v-for="one in classes"
        :key="one.id"
        :label="one.name"
        :value="one.things"
        :max="classes[0]?.things || 1"
        :to="preview ? undefined : `/classes/${one.id}`"
      />
    </CardContent>
  </Card>
</template>

<style scoped>
/* Needs attention: "Motherboard Asus ROG STRIX X870E-E · RAM missing". When
   the row runs out of room the name is cut, not what is missing: that never
   shrinks, and is cut only where it would leave the name less than ~6ch (or
   40% of a very narrow row), so up to 60% of the row it always shows whole.
   No floor on the name itself: a short one ("NAS") would leave a gap.
   The whole line is in the row's title. */
.t-dash__attention {
  display: flex;
  min-width: 0;
  white-space: nowrap;
}
.t-dash__attention-name,
.t-dash__attention-missing {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.t-dash__attention-name {
  flex: 0 1 auto;
}
.t-dash__attention-missing {
  flex: 0 0 auto;
  max-width: calc(100% - min(6ch, 40%));
  white-space: pre;
}
/* Tiles of about 170px, as many as fit and five a row at most (three were too
   big); of the ten the server sends, only whole rows show: three rows of two
   on a phone, two rows of three, four or five above. n tiles fit from
   n·170 + (n−1)·14 px (the tile's 170px and the 14px column gap of `.t-tiles`):
   4 from 722px, 5 from 906px. Change either and these two follow. */
.t-dash__recent {
  container-type: inline-size;
  grid-template-columns: repeat(auto-fill, minmax(max(170px, calc((100% - 4 * 14px) / 5)), 1fr));
}
@container (width < 722px) {
  .t-dash__recent > :nth-child(n + 7) {
    display: none;
  }
}
@container (722px <= width < 906px) {
  .t-dash__recent > :nth-child(n + 9) {
    display: none;
  }
}
@media (max-width: 767px) {
  .t-dash__recent {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
