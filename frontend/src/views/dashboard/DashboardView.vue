<script setup lang="ts">
import { computed, onMounted, ref, type Component } from 'vue'
import { useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import {
  AddOutline,
  ArrowForwardOutline,
  ChevronForwardOutline,
  CubeOutline,
  HeartOutline,
  ShieldCheckmarkOutline,
} from '@vicons/ionicons5'
import {
  DashboardHeader,
  EmptyState,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  MetricCard,
  MetricGrid,
  PageCard,
  PageShell,
  RankedBarRow,
  SearchInput,
  SectionHeader,
  ToneChip,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { Dashboard, PlaceSummary, Thing } from '../../api/contracts'
import CardAction from '../../components/CardAction.vue'
import ThingAvatar from '../../components/ThingAvatar.vue'
import ThingFormDrawer from '../../components/ThingFormDrawer.vue'
import ThingTile from '../../components/ThingTile.vue'
import { formatMoney } from '../../lib/currency'
import { formatDate, warrantyState } from '../../lib/things'
import type { ThingDraft } from '../../lib/thingForm'
import { useAuthStore } from '../../stores/auth'
import '../../styles/things.css'

const router = useRouter()
const auth = useAuthStore()

const board = ref<Dashboard | null>(null)
const places = ref<PlaceSummary[]>([])
const loading = ref(true)
const failure = ref('')
const query = ref('')
const adding = ref(false)
const addDefaults = ref<Partial<ThingDraft>>({})

const captures: {
  key: string
  icon: Component
  label: string
  sub: string
  draft: Partial<ThingDraft>
}[] = [
  {
    key: 'add',
    icon: AddOutline,
    label: 'Add thing',
    sub: 'Name it, drop it somewhere',
    draft: {},
  },
  {
    key: 'place',
    icon: CubeOutline,
    label: 'Add place',
    sub: 'A room, a shelf, a box',
    draft: { is_place: true },
  },
  {
    key: 'wish',
    icon: HeartOutline,
    label: 'Add wanted',
    sub: 'Something to get later',
    draft: { status: 'wanted' },
  },
]

function capture(draft: Partial<ThingDraft>) {
  addDefaults.value = draft
  adding.value = true
}

async function load() {
  failure.value = ''
  try {
    const [summary, top] = await Promise.all([api.dashboard(), api.places()])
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

// "5 owned things with a price"
const pricedText = computed(() => {
  const count = (board.value?.paid_by_currency ?? []).reduce((sum, row) => sum + row.things, 0)
  return count === 1 ? '1 owned thing' : `${count} owned things`
})

onMounted(load)
</script>

<template>
  <PageShell :padding-bottom="48">
    <DashboardHeader :username="auth.user?.username ?? ''" />

    <div class="t-stack">
      <PageCard compact>
        <form role="search" @submit.prevent="search">
          <SearchInput
            v-model="query"
            placeholder="Find a thing by name, model or serial…"
            aria-label="Find a thing"
          />
        </form>
      </PageCard>

      <div class="t-capture">
        <button
          v-for="item in captures"
          :key="item.key"
          type="button"
          class="t-capture__btn"
          :class="`t-capture__btn--${item.key}`"
          @click="capture(item.draft)"
        >
          <span class="t-capture__icon"
            ><n-icon :size="24"><component :is="item.icon" /></n-icon></span
          >
          <span class="t-capture__text">
            <span class="t-capture__label">{{ item.label }}</span>
            <span class="t-capture__sub">{{ item.sub }}</span>
          </span>
        </button>
      </div>

      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <LoadingState v-if="loading" label="Loading…" />

      <template v-else-if="board">
        <MetricGrid :columns="4" :mobile-columns="2">
          <MetricCard label="Things" :value="board.things" compact>
            <template #meta>{{
              board.added_last_7_days ? `+${board.added_last_7_days} this week` : 'none new this week'
            }}</template>
          </MetricCard>
          <MetricCard label="Places" :value="board.places" compact>
            <template #meta>{{ board.top_level_places }} top level</template>
          </MetricCard>
          <MetricCard label="Wanted" :value="board.status_counts.wanted" tone="brand" compact>
            <template #meta>to get later</template>
          </MetricCard>
          <MetricCard label="Gone" :value="board.status_counts.gone" compact>
            <template #meta>sold, given, thrown</template>
          </MetricCard>
        </MetricGrid>

        <PageCard v-if="!board.things">
          <EmptyState
            title="No things yet"
            description="Start with a place (Garage, Office) and put things inside it, or add a thing on its own."
          />
        </PageCard>

        <div v-else class="t-cols">
          <div class="t-stack">
            <PageCard>
              <SectionHeader title="Recently added" size="sm">
                <template #actions>
                  <CardAction label="All things" :icon="ArrowForwardOutline" to="/things" />
                </template>
              </SectionHeader>
              <div
                v-if="board.recently_added.length"
                class="inator-page-card__body t-tiles t-dash__recent"
              >
                <ThingTile
                  v-for="thing in board.recently_added"
                  :key="thing.id"
                  :thing="thing"
                  meta="path"
                  :badge="thing.status === 'owned' ? addedBadge(thing.created_at) : ''"
                />
              </div>
              <div v-else class="inator-page-card__body">
                <p class="t-empty">Only places so far.</p>
              </div>
            </PageCard>

            <PageCard flush>
              <SectionHeader
                title="Places"
                :hint="`${places.length} top level`"
                :flush="false"
                size="sm"
              >
                <template #actions>
                  <CardAction label="All places" :icon="ArrowForwardOutline" to="/places" />
                </template>
              </SectionHeader>
              <InteractiveRow
                v-for="(place, index) in places"
                :key="place.id"
                :last="index === places.length - 1"
                @activate="router.push(`/things/${place.id}`)"
              >
                <template #leading
                  ><ThingAvatar :name="place.name" :cover="place.cover" place /></template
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
                    <n-icon :size="16" class="t-dim"><ChevronForwardOutline /></n-icon>
                  </span>
                </template>
              </InteractiveRow>
              <p v-if="!places.length" class="t-empty t-inset"
                >No places yet: add a room or a box to sort things into.</p
              >
            </PageCard>
          </div>

          <div class="t-stack">
            <PageCard v-if="board.paid_by_currency.length">
              <SectionHeader title="What it cost" :hint="pricedText" size="sm" />
              <div class="inator-page-card__body t-dash__paid">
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
              </div>
            </PageCard>

            <PageCard flush>
              <SectionHeader
                title="Warranties ending"
                :hint="expired ? `${expired} expired` : 'next 60 days'"
                :flush="false"
                size="sm"
              >
                <template #actions>
                  <n-icon :size="16" class="t-muted"><ShieldCheckmarkOutline /></n-icon>
                </template>
              </SectionHeader>
              <InteractiveRow
                v-for="(item, index) in board.warranties_ending"
                :key="item.thing.id"
                :last="index === board.warranties_ending.length - 1"
                @activate="router.push(`/things/${item.thing.id}`)"
              >
                <template #leading
                  ><ThingAvatar :name="item.thing.name" :cover="item.thing.cover" /></template
                >
                <span class="t-line t-strong">{{ item.thing.name }}</span>
                <span class="t-meta">
                  <span class="t-line">until {{ formatDate(item.thing.warranty_until) }}</span>
                </span>
                <template #trailing>
                  <ToneChip
                    :tone="warrantyState(item.thing.warranty_until)?.tone ?? 'neutral'"
                    compact
                  >
                    {{ warrantyChip(item.days_left) }}
                  </ToneChip>
                </template>
              </InteractiveRow>
              <p v-if="!board.warranties_ending.length" class="t-empty t-inset">
                Nothing ends in the next 60 days.
              </p>
            </PageCard>

            <PageCard flush>
              <SectionHeader
                title="Needs attention"
                :hint="String(board.needs_attention_count)"
                :flush="false"
                size="sm"
              />
              <InteractiveRow
                v-for="(thing, index) in board.needs_attention"
                :key="thing.id"
                :last="index === board.needs_attention.length - 1"
                @activate="router.push(`/things/${thing.id}`)"
              >
                <span class="t-line">
                  <span class="t-strong">{{ thing.name }}</span>
                  <span class="t-dim"> · </span>
                  <span class="t-brand">{{ attentionText(thing) }}</span>
                </span>
                <template #trailing>
                  <n-icon :size="16" class="t-dim"><ChevronForwardOutline /></n-icon>
                </template>
              </InteractiveRow>
              <p v-if="!board.needs_attention.length" class="t-empty t-inset">
                {{
                  board.classes.length
                    ? 'Every thing has what its classes require.'
                    : 'Classes say what a thing needs (a Server needs a PSU).'
                }}
              </p>
            </PageCard>

            <PageCard>
              <SectionHeader title="Classes" :hint="String(board.classes.length)" size="sm">
                <template #actions>
                  <CardAction
                    v-if="board.classes.length"
                    label="All classes"
                    :icon="ArrowForwardOutline"
                    to="/classes"
                  />
                  <CardAction v-else label="New class" :icon="AddOutline" to="/classes/new" />
                </template>
              </SectionHeader>
              <div v-if="board.classes.length" class="inator-page-card__body t-dash__classes">
                <RankedBarRow
                  v-for="cls in board.classes.slice(0, 6)"
                  :key="cls.id"
                  :label="cls.name"
                  :value="cls.things_count"
                  :max="board.classes[0]?.things_count || 1"
                />
              </div>
              <div v-else class="inator-page-card__body">
                <p class="t-empty">
                  No classes yet: templates like Server or Phone give things fields and slots.
                </p>
              </div>
            </PageCard>
          </div>
        </div>
      </template>
    </div>

    <ThingFormDrawer v-model:show="adding" :initial="addDefaults" @saved="added" />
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
.t-dash__classes {
  display: grid;
  gap: 10px;
}
.t-capture {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.t-capture__btn {
  display: grid;
  justify-items: center;
  gap: 8px;
  min-width: 0;
  padding: 14px 8px 12px;
  border: 1px solid var(--inator-page-card-border);
  border-radius: 14px;
  background: var(--inator-page-card-background);
  color: inherit;
  font: inherit;
  cursor: pointer;
  transition: border-color 0.15s;
}
.t-capture__btn:hover {
  border-color: var(--color-brand);
}
.t-capture__btn--add {
  border-color: var(--color-brand);
  background: var(--color-brand);
  color: var(--color-brand-fg);
}
.t-capture__btn--add .t-capture__icon {
  background: rgba(0, 0, 0, 0.14);
  color: var(--color-brand-fg);
}
.t-capture__btn--add .t-capture__sub {
  color: rgba(22, 11, 2, 0.7);
}
.t-capture__btn--wish .t-capture__icon {
  background: var(--thing-wanted-soft);
  color: var(--thing-wanted);
}
.t-capture__icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: var(--thing-brand-soft);
  color: var(--color-brand);
}
.t-capture__text {
  display: grid;
  justify-items: center;
  gap: 2px;
  min-width: 0;
}
.t-capture__label {
  font-size: 13.5px;
  font-weight: 650;
  line-height: 1.2;
  text-align: center;
}
.t-capture__sub {
  display: none;
  color: var(--color-text-muted);
  font-size: 12.5px;
}
@media (min-width: 768px) {
  .t-capture {
    gap: 16px;
  }
  .t-capture__btn {
    grid-template-columns: auto minmax(0, 1fr);
    justify-items: start;
    align-items: center;
    gap: 14px;
    padding: 16px 18px;
    text-align: left;
  }
  .t-capture__text {
    justify-items: start;
  }
  .t-capture__label {
    font-size: 15px;
  }
  .t-capture__sub {
    display: block;
  }
}
.t-dash__recent {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
@media (max-width: 767px) {
  .t-dash__recent {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
