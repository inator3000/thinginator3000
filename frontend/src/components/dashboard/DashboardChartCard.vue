<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  Button,
  Card,
  CardAction,
  CardContent,
  CardEmpty,
  CardHeader,
  IconGlyph,
  icons,
  SelectChip,
} from '@inator3000/ui-kit/v2'
import type { DashboardChartResult } from '../../api/contracts'
import { formatMoney } from '../../lib/currency'
import {
  chartBarLink,
  chartPeriodLabel,
  numberText,
  thingsLink,
  thingsText,
} from '../../lib/dashboard'

// A chart card: its search's Things per week, month or year by when they
// were bought or added, counted or added up, as the server computed them.
// Money is one currency at a time, the default first, switched with the
// chip in the card's corner (prices are never converted). With
// click-through a bar opens its search narrowed to its period.
const props = defineProps<{
  title: string
  query: string
  // Its own header icon; none, or a name the kit lacks: the bars.
  icon?: string | null
  by: 'bought' | 'added'
  step: 'week' | 'month' | 'year'
  chart: DashboardChartResult
  // `price`, or a number field as `class.field`; none for a count.
  field?: string | null
  fieldLabel?: string | null
  unit?: string | null
  clickThrough?: boolean
  // In the card's dialog: its open link as the saved card has it, inert, and no bar opens.
  preview?: boolean
  // In Customize: the slot's bar carries the title, so no header of its own.
  customizing?: boolean
  // The member may change the card: a search or field that no longer reads offers Edit.
  editable?: boolean
}>()
const emit = defineEmits<{ edit: [] }>()

const series = computed(() => props.chart.series ?? [])
const currency = ref<string | null>(null)
// The default currency (first) until another is picked; a pick that the
// chart no longer has falls back to it.
watch(
  series,
  (now) => {
    if (!now.some((one) => one.currency === currency.value)) {
      currency.value = now[0]?.currency ?? null
    }
  },
  { immediate: true },
)
const shown = computed(
  () => series.value.find((one) => one.currency === currency.value) ?? series.value[0],
)
const currencies = computed(() =>
  series.value.map((one) => ({ value: one.currency ?? '', label: one.currency ?? '' })),
)
const open = computed(() => Boolean(props.clickThrough && !props.customizing))
const links = computed(() => open.value && !props.preview)
const per = computed(() => `${props.by} per ${props.step}`)
const periods = computed(() => props.chart.periods ?? [])
const values = computed(() => (shown.value?.values ?? []).map((value) => Number(value)))
// Bars rise from zero to the largest period; a period below zero (a number
// field can sum to less) draws none and is marked, its value in its label.
const max = computed(() => Math.max(0, ...values.value))
function barHeight(index: number): string {
  const value = values.value[index] ?? 0
  return max.value && value > 0 ? `${(value / max.value) * 100}%` : '0'
}
// A label under every few bars, counted back from the current period: about a
// dozen months or years, half a dozen weeks ("21 Sep" is wider); half as many
// on a narrow card. The others say theirs when read or hovered.
const fits = computed(() => (props.step === 'week' ? 6 : 12))
const every = computed(() => Math.max(1, Math.ceil(periods.value.length / fits.value)))
const everyNarrow = computed(() => Math.max(1, Math.ceil(periods.value.length / (fits.value / 2))))
function labelled(index: number, step: number): boolean {
  return (periods.value.length - 1 - index) % step === 0
}

function amountText(value: string | number): string {
  const one = shown.value
  if (one?.currency) return formatMoney(value, one.currency)
  return numberText(value, one?.unit)
}
const total = computed(() => amountText(shown.value?.total ?? 0))
// "bought in 12 months": beside the total, so the header keeps its room for the title.
const span = computed(() => {
  const count = periods.value.length
  return `${props.by} in ${count} ${props.step}${count === 1 ? '' : 's'}`
})
const fixable = computed(
  () =>
    props.editable &&
    !props.preview &&
    !props.customizing &&
    (props.chart.error === 'query' || props.chart.error === 'field'),
)
const empty = computed(() => {
  const chart = props.chart
  if (chart.error === 'query') {
    return `Its search no longer reads (${chart.message ?? 'a part of it'}): edit the card to fix it.`
  }
  if (chart.error === 'field') return 'Its field is gone: edit the card to pick another.'
  if (chart.error === 'slow') return 'This one took too long: it shows again on the next visit.'
  return ''
})
// What a sum adds up: "of 38 things" (with a price in this currency, a value of the field).
const counted = computed(() => (props.field ? `of ${thingsText(shown.value?.things ?? 0)}` : ''))

function barLabel(index: number): string {
  const start = periods.value[index] ?? ''
  const period =
    props.step === 'year'
      ? chartPeriodLabel(start, props.step)
      : `${chartPeriodLabel(start, props.step)} ${start.slice(0, 4)}`
  return `${period}: ${amountText(values.value[index] ?? 0)}`
}
</script>

<template>
  <Card class="t-chart">
    <CardHeader v-if="!customizing" :title="title">
      <template #icon><IconGlyph :value="icon" fallback="stats" /></template>
      <template v-if="currencies.length > 1 || (open && !empty)" #actions>
        <SelectChip
          v-if="currencies.length > 1"
          :model-value="currency ?? ''"
          :options="currencies"
          aria-label="Currency"
          @update:model-value="(value: string) => (currency = value)"
        />
        <CardAction
          v-if="open"
          :label="`Open ${title}`"
          :to="thingsLink(query)"
          :inert="preview || undefined"
          ><icons.next /></CardAction
        >
      </template>
    </CardHeader>
    <CardEmpty v-if="empty" :interactive="false">{{ empty }}</CardEmpty>
    <CardContent v-if="fixable">
      <Button size="small" @click="emit('edit')">Edit card</Button>
    </CardContent>
    <CardContent v-else-if="!empty" class="t-chart__body">
      <p class="t-chart__total">
        <strong class="t-num">{{ total }}</strong>
        <span>{{ span }}</span>
      </p>
      <ol class="t-chart__bars" :aria-label="`${title}, ${per}`">
        <li v-for="(start, index) in periods" :key="start" class="t-chart__col">
          <component
            :is="links ? RouterLink : 'span'"
            class="t-chart__hit"
            :class="{ 't-chart__hit--link': links }"
            v-bind="links ? { to: chartBarLink(query, by, start, step) } : { role: 'img' }"
            :aria-label="barLabel(index)"
            :title="barLabel(index)"
          >
            <span
              class="t-chart__bar"
              :class="{
                't-chart__bar--none': !values[index],
                't-chart__bar--below': (values[index] ?? 0) < 0,
              }"
              :style="{ height: barHeight(index) }"
            />
          </component>
          <span
            class="t-chart__label"
            :class="{ 't-chart__label--wide': !labelled(index, everyNarrow) }"
            aria-hidden="true"
            >{{
              labelled(index, every) ? chartPeriodLabel(start, step) : ''
            }}</span
          >
        </li>
      </ol>
      <p v-if="counted" class="t-empty">
        {{ counted
        }}<template v-if="currencies.length > 1"
          >. One currency at a time: prices are never converted.</template
        >
      </p>
    </CardContent>
  </Card>
</template>

<style scoped>
.t-chart__body {
  display: grid;
  gap: 10px;
  container-type: inline-size;
}
@container (max-width: 420px) {
  .t-chart__label--wide {
    visibility: hidden;
  }
}
.t-chart__total {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  margin: 0;
}
.t-chart__total strong {
  font-size: 20px;
  font-weight: 650;
}
.t-chart__total span {
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-chart__bars {
  display: grid;
  grid-auto-columns: minmax(0, 1fr);
  grid-auto-flow: column;
  gap: 3px;
  height: 150px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-chart__col {
  position: relative;
  display: grid;
  grid-template-rows: minmax(0, 1fr) 14px;
  gap: 4px;
  min-width: 0;
}
.t-chart__hit {
  display: flex;
  align-items: flex-end;
  min-height: 0;
  border-radius: 4px;
}
.t-chart__hit--link:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 1px;
}
.t-chart__bar {
  display: block;
  width: 100%;
  min-height: 2px;
  border-radius: 4px 4px 1px 1px;
  background: var(--color-brand);
  opacity: 0.85;
}
.t-chart__bar--none {
  background: var(--color-border);
}
/* Below zero: a muted mark under the baseline's height, not a bar. */
.t-chart__bar--below {
  background: var(--color-text-muted);
}
.t-chart__hit--link:hover .t-chart__bar {
  opacity: 1;
}
/* A label is wider than its bar on a narrow card: it reaches over its
   unlabelled neighbours, centred under its bar, the last one ending at the
   card's edge; the bars keep their equal widths. */
.t-chart__label {
  position: absolute;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 14px;
  white-space: nowrap;
}
.t-chart__col:last-child .t-chart__label {
  right: 0;
  left: auto;
  transform: none;
}
</style>
