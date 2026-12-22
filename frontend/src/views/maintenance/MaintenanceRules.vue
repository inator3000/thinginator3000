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
  TextTabs,
  ToneChip,
  useConfirmAction,
  useMediaQuery,
  useToast,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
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
import { dayKey, ruleChip, ruleDateLeft, ruleMatches, rulePastText } from '../../lib/maintenance'
import { refreshMaintenanceSummary } from '../../lib/maintenanceSummary'
import { useQuantitySteps } from '../../lib/quantitySteps'
import { highlightTokens } from '../../lib/thingQuery'
import { formatDate } from '../../lib/things'
import { inThisWorkspace } from '../../lib/workspaces'
import '../../styles/query-colors.css'

// The Maintenance page's Rules: each rule a card of what its search finds
// now, the date passed first, then by the day to act on (a bound counted
// from today is a lead time: `<+80d` acts 79 days before the date), then by
// the date. A row opens its thing; its menu
// snoozes it for a while or ignores it under this rule. Each card also shows
// its snoozed or ignored things, to bring one back. `focus` opens on a rule
// (a notification's link); `query` opens a new rule with that search
// (Create maintenance rule on Things); `search`, the page's search box,
// keeps the rules whose name or search has its words. A muted rule lists
// what it finds and tells no one (no notification, digest or badge).
const props = defineProps<{
  canEdit: boolean
  focus?: string | null
  query?: string | null
  search?: string
}>()
const emit = defineEmits<{ consumed: [] }>()

const toast = useToast()
const confirmAction = useConfirmAction()
// On a phone the card's summary has a line of its own under the title.
const phone = useMediaQuery('(max-width: 767px)')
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

// Only the reading: a change before it is saved, whatever comes of this.
async function refresh(id: string) {
  const read = await Promise.all([
    api.maintenanceRules().then((all) => all.items.find((one) => one.id === id)),
    loadThings(id),
  ]).catch(() => null)
  if (!read) {
    toast.error(
      'Saved, but the rule could not be read again. Reload the page to see it as it is now.',
    )
    return
  }
  const [rule] = read
  if (!rule) return
  rules.value = rules.value.map((one) => (one.id === id ? rule : one))
  void refreshMaintenanceSummary()
  // The last one brought back: its list has gone from the switch.
  const show = shown.value[id] ?? 'matching'
  if (show !== 'matching' && !rule[show]) pick(id, 'matching')
}

function pick(id: string, show: MaintenanceRuleShow) {
  shown.value = { ...shown.value, [id]: show }
  void loadThings(id)
}

// The switch to a rule's snoozed or ignored things shows only while it has
// some (or one of those lists is open).
function views(rule: MaintenanceRule) {
  return [
    { label: 'Matching', value: 'matching', count: rule.matching },
    ...(rule.snoozed ? [{ label: 'Snoozed', value: 'snoozed', count: rule.snoozed }] : []),
    ...(rule.ignored ? [{ label: 'Ignored', value: 'ignored', count: rule.ignored }] : []),
  ]
}
function switchable(rule: MaintenanceRule): boolean {
  return Boolean(
    rule.snoozed || rule.ignored || (shown.value[rule.id] ?? 'matching') !== 'matching',
  )
}

// The rule's search in the Things box's colours.
function pieces(q: string) {
  return highlightTokens(q).map((token) => ({
    text: q.slice(token.start, token.end),
    kind: `t-q-${token.kind}`,
  }))
}

// The rule's own menu: Edit, Mute or Unmute, Delete.
function ruleMenu(rule: MaintenanceRule): ActionMenuOption[] {
  return [
    { key: 'edit', label: 'Edit' },
    { key: 'mute', label: rule.muted ? 'Unmute' : 'Mute' },
    { type: 'divider', key: 'before-delete' },
    { key: 'delete', label: 'Delete', tone: 'danger' },
  ] as ActionMenuOption[]
}

async function ruleAct(rule: MaintenanceRule, key: string | number) {
  if (key === 'edit') return edit(rule)
  if (key === 'mute') return mute(rule)
  if (key === 'delete') return remove(rule)
}

async function mute(rule: MaintenanceRule) {
  try {
    const saved = await api.updateMaintenanceRule(rule.id, { muted: !rule.muted })
    rules.value = rules.value.map((one) => (one.id === rule.id ? saved : one))
    toast.success(
      saved.muted
        ? `“${rule.name}” muted: it tells no one, its things stay here`
        : `“${rule.name}” unmuted`,
    )
    void refreshMaintenanceSummary()
  } catch (error) {
    toast.error(requestFailureMessage(error, 'That could not be saved'))
  }
}

async function remove(rule: MaintenanceRule) {
  const yes = await confirmAction({
    title: `Delete “${rule.name}”?`,
    content: 'The rule goes for everyone in this workspace. The things stay as they are.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  try {
    await api.deleteMaintenanceRule(rule.id)
    deleted(rule.id)
    toast.success(`“${rule.name}” deleted`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The rule could not be deleted'))
  }
}

function count(rule: MaintenanceRule): string {
  return rule.matching === 1 ? '1 thing' : `${rule.matching} things`
}

function chip(item: MaintenanceRuleThing) {
  return item.snoozed_until || item.ignored ? null : ruleChip(item)
}

function left(rule: MaintenanceRule, item: MaintenanceRuleThing) {
  return rule.due_name && !item.snoozed_until && !item.ignored
    ? ruleDateLeft(item, rule.due_name)
    : null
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
    // Undo stands after a switch of workspace too: it is asked in this one.
    const here = inThisWorkspace()
    if (key === 'restore') toast.success(said)
    // A snooze or an ignore takes the thing off this list, so its toast
    // keeps Undo until dismissed.
    else
      toast.success(said, {
        duration: 0,
        action: { label: 'Undo', run: () => void restore(rule, item, here) },
      })
    await refresh(rule.id)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'That could not be saved'))
  }
}

async function restore(
  rule: MaintenanceRule,
  item: MaintenanceRuleThing,
  here: ReturnType<typeof inThisWorkspace>,
) {
  try {
    await api.setMaintenanceRuleThing(
      rule.id,
      item.thing.id,
      { snoozed_until: null, ignored: false },
      here,
    )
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
  void refreshMaintenanceSummary()
  await loadThings(rule.id)
}
function deleted(id: string) {
  rules.value = rules.value.filter((one) => one.id !== id)
  void refreshMaintenanceSummary()
}

const empty = computed(() => !loading.value && !failure.value && !rules.value.length)
// The rules the page's search keeps.
const visible = computed(() => rules.value.filter((rule) => ruleMatches(rule, props.search ?? '')))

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
    <Card v-else-if="!visible.length">
      <EmptyState title="No rule matches" description="Try another word." />
    </Card>
    <template v-else>
      <Card
        v-for="rule in visible"
        :id="`rule-${rule.id}`"
        :key="rule.id"
        :data-testid="`rule-${rule.name}`"
      >
        <CardHeader :title="rule.name" :badge="rule.muted ? 'Muted' : ''">
          <template v-if="!rule.problem && !phone" #aside>
            <span data-testid="rule-summary"
              >{{ count(rule)
              }}<template v-if="rule.overdue">
                · <span class="t-rule-past">{{ rulePastText(rule.overdue, rule.due_name) }}</span>
              </template></span
            >
          </template>
          <template v-if="canEdit" #actions>
            <ActionMenu
              :options="ruleMenu(rule)"
              :aria-label="`${rule.name}: actions`"
              variant="quiet"
              size="small"
              @select="ruleAct(rule, $event)"
            />
          </template>
        </CardHeader>
        <CardContent class="t-rule-tools">
          <span
            v-if="!rule.problem && phone"
            class="t-mono t-meta t-rule-summary"
            data-testid="rule-summary"
            >{{ count(rule)
            }}<template v-if="rule.overdue">
              · <span class="t-rule-past">{{ rulePastText(rule.overdue, rule.due_name) }}</span>
            </template></span
          >
          <code class="t-mono t-rule-q" :title="rule.q"
            ><span v-for="(piece, at) in pieces(rule.q)" :key="at" :class="piece.kind">{{
              piece.text
            }}</span></code
          >
          <TextTabs
            v-if="switchable(rule)"
            :model-value="shown[rule.id] ?? 'matching'"
            :tabs="views(rule)"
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
              <ThingThumb :name="item.thing.name" :cover="item.thing.cover" />
            </template>
            <span class="t-strong t-clamp-2">{{ item.thing.name }}</span>
            <span class="t-meta t-rule-row__meta">
              <ToneChip v-if="chip(item)" :tone="chip(item)?.tone" compact>{{
                chip(item)?.text
              }}</ToneChip>
              <span v-if="meta(rule, item)"
                >{{ meta(rule, item)
                }}<template v-if="left(rule, item)">
                  ·
                  <span class="t-rule-left" :class="{ 't-rule-past': left(rule, item)?.past }">{{
                    left(rule, item)?.text
                  }}</span></template
                ></span
              >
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
.t-rule-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  /* Its sides are the card's inset (the title's and rows' left edge); its top stays flush under
     the header, as it was. */
  padding-top: 0;
}
/* The rule's search: a quiet code chip, cut to a line with the whole in its title. */
.t-rule-q {
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  padding: 2px 8px;
  border-radius: 6px;
  background: color-mix(in srgb, var(--color-text-muted) 10%, transparent);
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 20px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* On a phone: the card's summary on a line of its own under the title. */
.t-rule-summary {
  flex: 1 0 100%;
}
.t-rule-past {
  color: var(--color-danger, var(--color-error, var(--ik-tone-danger-fallback)));
}
/* "in 72 days", "expired 3 days ago": one piece, wrapped as a whole. */
.t-rule-left {
  white-space: nowrap;
}
.t-rule-row__meta {
  flex-wrap: wrap;
}
</style>
