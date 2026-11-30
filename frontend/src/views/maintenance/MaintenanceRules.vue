<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  ActionMenu,
  type ActionMenuOption,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardRows,
  EmptyState,
  InlineNotice,
  Loading,
  Row,
  SegmentedPicker,
  ToneChip,
  useToast,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type {
  MaintenanceRule,
  MaintenanceRuleShow,
  MaintenanceRuleThing,
  Purchase,
  PurchaseSaved,
} from '../../api/contracts'
import MaintenanceRuleModal from '../../components/MaintenanceRuleModal.vue'
import QuantitySteps from '../../components/QuantitySteps.vue'
import PurchaseModal from '../../components/PurchaseModal.vue'
import ThingThumb from '../../components/ThingThumb.vue'
import { dayKey, dueState } from '../../lib/maintenance'
import { useQuantitySteps } from '../../lib/quantitySteps'
import { formatDate } from '../../lib/things'

// The Maintenance page's Rules: each rule a card of what its search finds
// now, the overdue first, then by due day. A row opens its thing; its menu
// snoozes it for a while or ignores it under this rule. Each card also shows
// its snoozed or ignored things, to bring one back. `focus` opens on a rule
// (a notification's link); `query` opens a new rule with that search
// (Create maintenance rule on Things).
const props = defineProps<{
  canEdit: boolean
  focus?: string | null
  query?: string | null
}>()
const emit = defineEmits<{ consumed: [] }>()

const toast = useToast()
const quantitySteps = useQuantitySteps()
const rules = ref<MaintenanceRule[]>([])
const loading = ref(true)
const failure = ref('')
// Per rule: which of its lists shows, what it holds, and whether it loads.
const shown = ref<Record<string, MaintenanceRuleShow>>({})
const things = ref<Record<string, { items: MaintenanceRuleThing[]; total: number }>>({})
const pending = ref<Record<string, boolean>>({})
const editing = ref<MaintenanceRule | null>(null)
const editorOpen = ref(false)
const startQuery = ref('')

const SNOOZES = [
  { days: 7, label: 'Snooze 7 days' },
  { days: 30, label: 'Snooze 30 days' },
  { days: 90, label: 'Snooze 90 days' },
]

async function load() {
  failure.value = ''
  try {
    rules.value = (await api.maintenanceRules()).items
    await Promise.all(rules.value.map((rule) => loadThings(rule.id)))
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The rules could not be loaded')
  } finally {
    loading.value = false
  }
}

async function loadThings(id: string) {
  const show = shown.value[id] ?? 'matching'
  pending.value = { ...pending.value, [id]: true }
  try {
    const page = await api.maintenanceRuleThings(id, show)
    if ((shown.value[id] ?? 'matching') !== show) return
    things.value = { ...things.value, [id]: { items: page.items, total: page.total } }
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The things could not be loaded'))
  } finally {
    pending.value = { ...pending.value, [id]: false }
  }
}

async function refresh(id: string) {
  const [rule] = await Promise.all([
    api.maintenanceRules().then((all) => all.items.find((one) => one.id === id)),
    loadThings(id),
  ])
  if (rule) rules.value = rules.value.map((one) => (one.id === id ? rule : one))
}

function pick(id: string, show: MaintenanceRuleShow) {
  shown.value = { ...shown.value, [id]: show }
  void loadThings(id)
}

function views(rule: MaintenanceRule) {
  return [
    { label: 'Matching', value: 'matching' },
    { label: `Snoozed ${rule.snoozed}`, value: 'snoozed' },
    { label: `Ignored ${rule.ignored}`, value: 'ignored' },
  ]
}

function summary(rule: MaintenanceRule): string {
  if (rule.problem) return ''
  const parts = [rule.matching === 1 ? '1 thing' : `${rule.matching} things`]
  if (rule.overdue) parts.push(`${rule.overdue} overdue`)
  return parts.join(' · ')
}

function due(item: MaintenanceRuleThing) {
  return item.due_on ? dueState({ scheduled_on: item.due_on, done_on: null }) : null
}

function meta(rule: MaintenanceRule, item: MaintenanceRuleThing): string {
  if (item.snoozed_until) return `Snoozed until ${formatDate(item.snoozed_until)}`
  if (item.ignored) return 'Ignored'
  if (item.due_on && rule.due_name) return `${rule.due_name} ${formatDate(item.due_on)}`
  // A counted thing's count, where no − and + show it.
  if (item.thing.counted && !props.canEdit)
    return item.thing.quantity ? `Quantity ${item.thing.quantity}` : 'Out of stock'
  return ''
}

function menu(rule: MaintenanceRule, item: MaintenanceRuleThing): ActionMenuOption[] {
  if (item.ignored) return [{ key: 'restore', label: 'Stop ignoring' }]
  if (item.snoozed_until) return [{ key: 'restore', label: 'Stop snoozing' }]
  return [
    // Running low: one more of it, from its latest purchase, into its quantity.
    { key: 'buy', label: 'Buy more' },
    { type: 'divider', key: 'before-snooze' },
    ...SNOOZES.map((one) => ({ key: `snooze-${one.days}`, label: one.label })),
    { type: 'divider', key: 'before-ignore' },
    { key: 'ignore', label: `Ignore for “${rule.name}”` },
  ] as ActionMenuOption[]
}

function plusDays(days: number): string {
  const day = new Date()
  day.setDate(day.getDate() + days)
  return dayKey(day)
}

// ``quantity``: the count the row shows (its − and + may be ahead of the
// server's answer), so Buy more adds to what was seen.
const buying = ref<{
  rule: MaintenanceRule
  item: MaintenanceRuleThing
  quantity: number
} | null>(null)
const buyingLatest = ref<Purchase | null>(null)
const buyOpen = ref(false)

async function buyMore(rule: MaintenanceRule, item: MaintenanceRuleThing) {
  try {
    buyingLatest.value = (await api.purchases(item.thing.id)).items[0] ?? null
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The purchases could not be loaded'))
    return
  }
  buying.value = { rule, item, quantity: quantitySteps.count(item.thing) }
  buyOpen.value = true
}

async function bought(saved: PurchaseSaved) {
  const was = buying.value
  if (!was) return
  toast.success(`${was.item.thing.name}: ${saved.thing_quantity} now`)
  // Bought enough, it may no longer be found.
  await refresh(was.rule.id)
}

async function act(rule: MaintenanceRule, item: MaintenanceRuleThing, key: string | number) {
  if (key === 'buy') return buyMore(rule, item)
  const name = item.thing.name
  let body: { snoozed_until: string | null; ignored: boolean }
  let said: string
  if (key === 'ignore') {
    body = { snoozed_until: null, ignored: true }
    said = `${name} ignored for “${rule.name}”`
  } else if (key === 'restore') {
    body = { snoozed_until: null, ignored: false }
    said = `${name} is back`
  } else {
    const days = Number(String(key).replace('snooze-', ''))
    body = { snoozed_until: plusDays(days), ignored: false }
    said = `${name} snoozed until ${formatDate(body.snoozed_until ?? '')}`
  }
  try {
    await api.setMaintenanceRuleThing(rule.id, item.thing.id, body)
    if (key === 'restore') toast.success(said)
    // A snooze or an ignore takes the thing off this list, so its toast
    // keeps Undo until dismissed.
    else
      toast.success(said, {
        duration: 0,
        action: { label: 'Undo', run: () => void restore(rule, item) },
      })
    await refresh(rule.id)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'That could not be saved'))
  }
}

async function restore(rule: MaintenanceRule, item: MaintenanceRuleThing) {
  try {
    await api.setMaintenanceRuleThing(rule.id, item.thing.id, {
      snoozed_until: null,
      ignored: false,
    })
    await refresh(rule.id)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'That could not be undone'))
  }
}

function create(query = '') {
  editing.value = null
  startQuery.value = query
  editorOpen.value = true
}
function edit(rule: MaintenanceRule) {
  editing.value = rule
  startQuery.value = ''
  editorOpen.value = true
}
async function saved(rule: MaintenanceRule) {
  const known = rules.value.some((one) => one.id === rule.id)
  rules.value = known
    ? rules.value.map((one) => (one.id === rule.id ? rule : one))
    : [...rules.value, rule].sort((a, b) => a.name.localeCompare(b.name))
  toast.success(known ? `“${rule.name}” saved` : `“${rule.name}” created`)
  await loadThings(rule.id)
}
function deleted(id: string) {
  rules.value = rules.value.filter((one) => one.id !== id)
}

const empty = computed(() => !loading.value && !failure.value && !rules.value.length)

onMounted(async () => {
  if (props.query && props.canEdit) {
    create(props.query)
    emit('consumed')
  }
  await load()
  if (props.focus) {
    await nextTick()
    document.getElementById(`rule-${props.focus}`)?.scrollIntoView({ block: 'start' })
  }
})
watch(
  () => props.query,
  (query) => {
    if (query && props.canEdit) {
      create(query)
      emit('consumed')
    }
  },
)
defineExpose({ create })
</script>

<template>
  <div class="t-stack">
    <Card v-if="loading"
      ><CardContent><Loading compact /></CardContent></Card
    >
    <Card v-else-if="failure">
      <CardContent>
        <InlineNotice tone="error">
          {{ failure }}
          <template #actions>
            <Button size="small" @click="load()">Try again</Button>
          </template>
        </InlineNotice>
      </CardContent>
    </Card>
    <Card v-else-if="empty">
      <EmptyState
        title="No rules yet"
        description="A rule is a search: every thing it finds shows up here, such as SIM cards expiring within 60 days (sim.expiry<+60d)."
      >
        <template v-if="canEdit" #actions>
          <Button variant="primary" @click="create()">New rule</Button>
        </template>
      </EmptyState>
    </Card>
    <template v-else>
      <div v-if="canEdit" class="t-rules-head">
        <Button size="small" @click="create()">New rule</Button>
      </div>
      <Card
        v-for="rule in rules"
        :id="`rule-${rule.id}`"
        :key="rule.id"
        :data-testid="`rule-${rule.name}`"
      >
        <CardHeader :title="rule.name" :hint="summary(rule)" :description="rule.q">
          <template v-if="canEdit" #actions>
            <Button size="small" variant="ghost" @click="edit(rule)">Edit</Button>
          </template>
        </CardHeader>
        <CardContent padding="compact" class="t-rule-tools">
          <SegmentedPicker
            :model-value="shown[rule.id] ?? 'matching'"
            :options="views(rule)"
            size="small"
            fit="content"
            :aria-label="`${rule.name}: show`"
            @update:model-value="pick(rule.id, $event as MaintenanceRuleShow)"
          />
        </CardContent>
        <CardContent v-if="rule.problem">
          <InlineNotice tone="warning">
            This search no longer works ({{ rule.problem.message }}), so it finds nothing. Edit the
            rule to fix it.
          </InlineNotice>
        </CardContent>
        <CardContent v-else-if="pending[rule.id] && !things[rule.id]">
          <Loading compact />
        </CardContent>
        <CardContent v-else-if="!things[rule.id]?.items.length">
          <span class="t-meta">{{
            (shown[rule.id] ?? 'matching') === 'matching'
              ? 'Nothing matches right now.'
              : (shown[rule.id] ?? 'matching') === 'snoozed'
                ? 'Nothing is snoozed.'
                : 'Nothing is ignored.'
          }}</span>
        </CardContent>
        <CardRows v-else>
          <Row
            v-for="item in things[rule.id]?.items ?? []"
            :key="item.thing.id"
            :to="`/things/${item.thing.id}`"
          >
            <template #leading>
              <ThingThumb
                :name="item.thing.name"
                :place="item.thing.is_place"
                :cover="item.thing.cover"
              />
            </template>
            <span class="t-strong t-clamp-2">{{ item.thing.name }}</span>
            <span class="t-meta t-rule-row__meta">
              <ToneChip
                v-if="due(item) && !item.snoozed_until && !item.ignored"
                :tone="due(item)?.tone"
                compact
                >{{
                  due(item)?.text
                }}</ToneChip
              >
              <span v-if="meta(rule, item)">{{ meta(rule, item) }}</span>
            </span>
            <template v-if="canEdit" #actions>
              <!-- A counted thing (low stock): take one or restock right here. -->
              <QuantitySteps
                v-if="item.thing.counted"
                :quantity="quantitySteps.count(item.thing)"
                :name="item.thing.name"
                @step="quantitySteps.step(item.thing, $event)"
              />
              <ActionMenu
                :options="menu(rule, item)"
                :aria-label="`${item.thing.name}: rule actions`"
                variant="quiet"
                size="small"
                @select="act(rule, item, $event)"
              />
            </template>
          </Row>
        </CardRows>
        <CardContent v-if="(things[rule.id]?.total ?? 0) > (things[rule.id]?.items.length ?? 0)">
          <span class="t-meta">
            Showing {{ things[rule.id]?.items.length }} of {{ things[rule.id]?.total }}.
            <RouterLink :to="{ path: '/things', query: { q: rule.q } }">See them all</RouterLink>
          </span>
        </CardContent>
      </Card>
    </template>
    <PurchaseModal
      v-if="buying"
      v-model:show="buyOpen"
      :thing-id="buying.item.thing.id"
      :thing-quantity="buying.quantity"
      :latest="buyingLatest"
      @saved="bought"
    />
    <MaintenanceRuleModal
      v-if="canEdit"
      v-model:show="editorOpen"
      :rule="editing"
      :query="startQuery"
      @saved="saved"
      @deleted="deleted"
    />
  </div>
</template>

<style scoped>
.t-rules-head {
  display: flex;
  justify-content: flex-end;
}
.t-rule-tools {
  padding-top: 0;
}
.t-rule-row__meta {
  flex-wrap: wrap;
}
</style>
