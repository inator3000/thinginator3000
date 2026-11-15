<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Card,
  CardAction,
  CardContent,
  CardEmpty,
  CardHeader,
  CardRows,
  DashboardHeader,
  EmptyState,
  Icon,
  icons,
  InlineNotice,
  Loading,
  localDateKey,
  MetricCard,
  MetricGrid,
  PageAction,
  PageShell,
  RankedBarRow,
  Row,
  SearchInput,
  ToneChip,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { Dashboard, PlaceSummary, Thing } from '../../api/contracts'
import ThingThumb from '../../components/ThingThumb.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import ThingTile from '../../components/ThingTile.vue'
import { formatMoney } from '../../lib/currency'
import { dueChip } from '../../lib/maintenance'
import { formatDate, WARRANTY_SOON_DAYS, warrantyState } from '../../lib/things'
import { useAuthStore } from '../../stores/auth'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const router = useRouter()
const auth = useAuthStore()

const board = ref<Dashboard | null>(null)
const places = ref<PlaceSummary[]>([])
const loading = ref(true)
const failure = ref('')
const query = ref('')
const adding = ref(false)

async function load() {
  failure.value = ''
  try {
    // Overdue and days left count on the browser's calendar, like each row's chip.
    const [summary, top] = await Promise.all([api.dashboard(localDateKey()), api.places()])
    board.value = summary
    places.value = top.items
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The dashboard could not be loaded')
  } finally {
    loading.value = false
  }
}

function search() {
  const q = query.value.trim()
  void router.push(q ? { path: '/things', query: { q } } : '/things')
}

function added(thing: Thing) {
  void router.push(`/things/${thing.id}`)
}

const expired = computed(
  () => board.value?.warranties_ending.filter((item) => item.days_left < 0).length ?? 0,
)

function addedBadge(iso: string) {
  const day = new Date(iso)
  const today = new Date()
  if (day.toDateString() === today.toDateString()) return 'Today'
  return day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}

/** Under a due entry's title: the day, what it will cost, then its Thing (cut first). */
function dueMeta(item: Dashboard['maintenance_due'][number]) {
  const cost = formatMoney(item.cost, item.currency)
  return [formatDate(item.scheduled_on), cost, item.thing.name].filter(Boolean).join(' · ')
}

// The workspace's "Warranty ends soon" that "Warranties ending" was picked
// with: how far ahead it looks, and from when its chips are amber.
const soonDays = computed(() => board.value?.warranty_soon_days ?? WARRANTY_SOON_DAYS)
/** "next 30 days": how far ahead the list looks. */
const warrantyWindow = computed(() => {
  const days = soonDays.value
  if (days === 0) return 'today'
  return days === 1 ? 'next day' : `next ${days} days`
})
const noWarrantyText = computed(() =>
  warrantyWindow.value === 'today'
    ? 'Nothing ends today.'
    : `Nothing ends in the ${warrantyWindow.value}.`,
)

/** The chip of a warranty row: the Thing page's wording, short. */
function warrantyChip(days: number) {
  if (days < 0) return 'expired'
  if (days === 0) return 'today'
  return days === 1 ? '1 day' : `${days} days`
}

function attentionText(thing: { missing_required: string[] }) {
  const [first, ...rest] = thing.missing_required
  return rest.length ? `${first} +${rest.length} missing` : `${first} missing`
}

// How many owned Things the totals add up: those with a price (each in one
// currency, so the per-currency counts add). Said as such: "199 owned
// things" read as every owned thing.
const pricedText = computed(() => {
  const count = (board.value?.paid_by_currency ?? []).reduce((sum, row) => sum + row.things, 0)
  return count === 1 ? '1 thing with a price' : `${count} things with a price`
})

onMounted(load)
// Settings opens over this page: a warranty window saved there changes which
// warranties the card lists (0 days after the end: no ended one at all).
const settings = useSettingsStore()
// A viewer of the workspace adds nothing from here.
const canEdit = settings.canEdit()
watch(
  () => settings.warrantyWindowsSaved,
  () => void load(),
)
</script>

<template>
  <PageShell>
    <DashboardHeader :username="auth.user?.username ?? ''">
      <template v-if="canEdit" #actions>
        <PageAction label="Add thing" @click="adding = true">
          <template #icon><Icon name="add" /></template>
        </PageAction>
      </template>
    </DashboardHeader>

    <div class="t-stack">
      <Card>
        <CardContent padding="compact">
          <form role="search" @submit.prevent="search">
            <SearchInput
              v-model="query"
              placeholder="Find a thing by name, model or serial…"
              aria-label="Find a thing"
            />
          </form>
        </CardContent>
      </Card>

      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <Loading v-if="loading" label="Loading…" />

      <template v-else-if="board">
        <!-- Each count opens what it counts: the things (places are counted apart), the places, the things of a status. -->
        <MetricGrid :columns="4">
          <MetricCard
            label="Things"
            :value="board.things"
            :to="{ path: '/things', query: { q: '-is:place' } }"
            compact
          >
            <template #meta>{{
              board.added_last_7_days ? `+${board.added_last_7_days} this week` : 'none new this week'
            }}</template>
          </MetricCard>
          <MetricCard label="Places" :value="board.places" to="/places" compact>
            <template #meta>{{ board.top_level_places }} top level</template>
          </MetricCard>
          <MetricCard
            label="Wanted"
            :value="board.status_counts.wanted"
            tone="brand"
            :to="{ path: '/things', query: { q: 'status:wanted -is:place' } }"
            compact
          >
            <template #meta>to get later</template>
          </MetricCard>
          <MetricCard
            label="Gone"
            :value="board.status_counts.gone"
            :to="{ path: '/things', query: { q: 'status:gone -is:place' } }"
            compact
          >
            <template #meta>sold, given, thrown</template>
          </MetricCard>
        </MetricGrid>

        <Card v-if="!board.things && !board.places">
          <EmptyState
            title="No things yet"
            description="Start with a place (Garage, Office) and put things inside it, or add a thing on its own."
          />
        </Card>

        <div v-else class="t-cols">
          <div class="t-stack">
            <Card>
              <CardHeader title="Recently added">
                <template #actions>
                  <CardAction label="All things" :to="{ path: '/things', query: { q: '' } }"
                    ><icons.next /></CardAction
                  >
                </template>
              </CardHeader>
              <CardContent v-if="board.recently_added.length" class="t-tiles t-dash__recent">
                <ThingTile
                  v-for="thing in board.recently_added"
                  :key="thing.id"
                  :thing="thing"
                  meta="path"
                  :badge="thing.status === 'owned' ? addedBadge(thing.created_at) : ''"
                />
              </CardContent>
              <CardEmpty v-else :interactive="false">Only places so far.</CardEmpty>
            </Card>

            <Card>
              <CardHeader title="Places" :hint="`${places.length} top level`">
                <template #actions>
                  <CardAction label="All places" to="/places"><icons.next /></CardAction>
                </template>
              </CardHeader>
              <CardRows v-if="places.length">
                <Row
                  v-for="place in places"
                  :key="place.id"
                  @activate="router.push(`/things/${place.id}`)"
                >
                  <template #leading
                    ><ThingThumb :name="place.name" :cover="place.cover" place /></template
                  >
                  <span class="t-line t-strong">{{ place.name }}</span>
                  <span class="t-meta">
                    <span class="t-line">{{
                      place.preview.length ? place.preview.join(' · ') : 'empty'
                    }}</span>
                  </span>
                  <template #trailing>
                    <span class="t-trail">
                      <span class="t-mono t-muted t-row__trailing">{{
                        place.descendants_count
                      }}</span>
                      <Icon name="forward" :size="16" class="t-dim" />
                    </span>
                  </template>
                </Row>
              </CardRows>
              <CardEmpty v-else :interactive="false">
                No places yet: add a room or a box to sort things into.
              </CardEmpty>
            </Card>
          </div>

          <div class="t-stack">
            <Card v-if="board.paid_by_currency.length">
              <CardHeader title="What it cost" :hint="pricedText" />
              <CardContent class="t-dash__paid">
                <p class="t-dash__paid-total t-num">
                  <span
                    v-for="row in board.paid_by_currency"
                    :key="row.currency"
                    class="t-dash__paid-item"
                    :title="`${row.things} ${row.things === 1 ? 'thing' : 'things'} in ${row.currency}`"
                    >{{
                      formatMoney(row.total, row.currency)
                    }}</span
                  >
                </p>
                <p v-if="board.paid_by_currency.length > 1" class="t-empty">
                  One total per currency: prices are never converted.
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader
                title="Warranties ending"
                :hint="expired ? `${expired} expired` : warrantyWindow"
              >
                <template #icon><icons.warranty /></template>
              </CardHeader>
              <CardRows v-if="board.warranties_ending.length">
                <Row
                  v-for="item in board.warranties_ending"
                  :key="item.thing.id"
                  @activate="router.push(`/things/${item.thing.id}`)"
                >
                  <template #leading
                    ><ThingThumb :name="item.thing.name" :cover="item.thing.cover" /></template
                  >
                  <span class="t-line t-strong">{{ item.thing.name }}</span>
                  <span class="t-meta">
                    <span class="t-line">until {{ formatDate(item.thing.warranty_until) }}</span>
                  </span>
                  <template #trailing>
                    <ToneChip
                      :tone="
                        warrantyState(item.thing.warranty_until, undefined, soonDays)
                          ?.tone ?? 'neutral'
                      "
                      compact
                    >
                      {{ warrantyChip(item.days_left) }}
                    </ToneChip>
                  </template>
                </Row>
              </CardRows>
              <CardEmpty v-else :interactive="false">{{ noWarrantyText }}</CardEmpty>
            </Card>

            <Card v-if="board.maintenance_due.length">
              <CardHeader
                title="Maintenance due"
                :hint="
                  board.maintenance_overdue_count
                    ? `${board.maintenance_overdue_count} overdue`
                    : 'next 30 days'
                "
              >
                <template #icon><icons.maintenance /></template>
              </CardHeader>
              <CardRows>
                <Row
                  v-for="item in board.maintenance_due"
                  :key="item.id"
                  @activate="router.push(`/things/${item.thing.id}`)"
                >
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
                </Row>
              </CardRows>
              <CardContent v-if="board.maintenance_due_count > board.maintenance_due.length">
                <p class="t-empty">
                  {{ board.maintenance_due_count - board.maintenance_due.length }}
                  more due: see their things.
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader title="Needs attention" :hint="String(board.needs_attention_count)" />
              <CardRows v-if="board.needs_attention.length">
                <Row
                  v-for="thing in board.needs_attention"
                  :key="thing.id"
                  @activate="router.push(`/things/${thing.id}`)"
                >
                  <span class="t-line">
                    <span class="t-strong">{{ thing.name }}</span>
                    <span class="t-dim"> · </span>
                    <span class="t-brand">{{ attentionText(thing) }}</span>
                  </span>
                  <template #trailing>
                    <Icon name="forward" :size="16" class="t-dim" />
                  </template>
                </Row>
              </CardRows>
              <CardEmpty v-else :interactive="false">
                {{
                  board.classes.length
                    ? 'Every thing has what its classes require.'
                    : 'Classes say what a thing needs (a Server needs a PSU).'
                }}
              </CardEmpty>
            </Card>

            <Card>
              <CardHeader title="Classes" :hint="String(board.classes.length)">
                <template #actions>
                  <CardAction v-if="board.classes.length" label="All classes" to="/classes">
                    <icons.next />
                  </CardAction>
                  <CardAction v-else-if="canEdit" label="New class" to="/classes/new"
                    ><icons.add /></CardAction
                  >
                </template>
              </CardHeader>
              <CardContent v-if="board.classes.length">
                <RankedBarRow
                  v-for="cls in board.classes.slice(0, 6)"
                  :key="cls.id"
                  :label="cls.name"
                  :value="cls.things_count"
                  :max="board.classes[0]?.things_count || 1"
                  :to="`/classes/${cls.id}`"
                />
              </CardContent>
              <CardEmpty v-else :interactive="false">
                No classes yet: templates like Server or Phone give things fields and slots.
              </CardEmpty>
            </Card>
          </div>
        </div>
      </template>
    </div>

    <ThingFormModal v-model:show="adding" @saved="added" />
  </PageShell>
</template>

<style scoped>
.t-dash__paid {
  display: grid;
  gap: 6px;
}
.t-dash__paid-total {
  margin: 0;
  font-size: 20px;
  font-weight: 650;
  line-height: 1.3;
}
/* ₴145,000 · €1,849 · $320: an amount never breaks, the list wraps between them. */
.t-dash__paid-item {
  white-space: nowrap;
}
.t-dash__paid-item + .t-dash__paid-item::before {
  content: ' · ';
  color: var(--color-text-muted);
  font-weight: 400;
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
