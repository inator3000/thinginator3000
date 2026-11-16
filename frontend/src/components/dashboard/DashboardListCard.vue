<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import {
  Card,
  CardAction,
  CardContent,
  CardEmpty,
  CardHeader,
  CardRows,
  icons,
  Row,
} from '@inator/ui-kit/v2'
import type { DashboardCardResult } from '../../api/contracts'
import { moneyLines, numberText, rowValueText, thingsText, valuedText } from '../../lib/dashboard'
import ThingThumb from '../ThingThumb.vue'

// A card from a list: its Things counted ("9 things"), added up ("€1,240
// total", a line per currency), averaged ("avg RAM 64 GB") or the largest of
// them by a field, as the server computed them. The header opens the list.
const props = defineProps<{
  title: string
  listId: string
  aggregate: 'count' | 'sum' | 'avg' | 'top'
  // `price`, or a number field as `class.field`.
  field?: string | null
  fieldLabel?: string | null
  unit?: string | null
  result: DashboardCardResult
  // In the Add card dialog: no link out, the header names it a preview.
  preview?: boolean
  // In Customize: the slot's bar carries the title, so no header of its own.
  customizing?: boolean
}>()

const router = useRouter()

const price = computed(() => props.field?.toLowerCase() === 'price')
const lines = computed(() => moneyLines(props.result))
const amount = computed(() => {
  if (props.result.amount === null || props.result.amount === undefined) return ''
  return numberText(props.result.amount, props.unit)
})
// Short, beside the title: what a top ranks by. How many Things a total
// counts goes under it, where a phone has room for it.
const hint = computed(() =>
  props.aggregate === 'top' && !props.result.error
    ? `by ${price.value ? 'price' : (props.fieldLabel ?? 'value')}`
    : '',
)
// "avg RAM 64 GB", "total RAM 512 GB": the word apart, the amount in the big type.
const numberWord = computed(
  () => `${props.aggregate === 'avg' ? 'avg' : 'total'} ${props.fieldLabel ?? ''} `,
)
const counted = computed(() => valuedText(props.result, price.value))
const empty = computed(() => {
  const result = props.result
  if (result.error === 'query') return "The list's search no longer reads: open the list to fix it."
  if (result.error === 'field') return 'Its field is gone: edit the card to pick another.'
  if (props.aggregate === 'top' && !result.rows?.length) {
    return result.others
      ? `None priced in the default currency (${thingsText(result.others)} in others).`
      : 'None of its things has a value yet.'
  }
  if ((props.aggregate === 'sum' || props.aggregate === 'avg') && !result.valued) {
    return result.things ? 'None of its things has a value yet.' : 'The list is empty.'
  }
  return ''
})
</script>

<template>
  <Card class="t-dash-list">
    <CardHeader v-if="!customizing" :title="title" :hint="hint">
      <template #icon><icons.lists /></template>
      <template v-if="!preview" #actions>
        <CardAction :label="`Open ${title}`" :to="`/lists/${listId}`"><icons.next /></CardAction>
      </template>
    </CardHeader>
    <CardEmpty v-if="empty" :interactive="false">{{ empty }}</CardEmpty>
    <CardContent v-else-if="aggregate === 'count'">
      <p class="t-dash-list__big t-num">{{ thingsText(result.things ?? 0) }}</p>
    </CardContent>
    <CardContent v-else-if="aggregate === 'sum' || aggregate === 'avg'">
      <p v-if="price" class="t-dash-list__big t-num">
        <span v-if="aggregate === 'avg'" class="t-dash-list__word">avg </span>
        <span v-for="(line, index) in lines" :key="index" class="t-dash-list__item">{{
          line
        }}</span>
        <span v-if="aggregate === 'sum'" class="t-dash-list__word"> total</span>
      </p>
      <p v-else class="t-dash-list__big t-num">
        <span class="t-dash-list__word">{{ numberWord }}</span>{{ amount }}
      </p>
      <p class="t-empty">
        {{ counted
        }}<template v-if="price && lines.length > 1"
          >. One per currency: prices are never converted.</template
        >
      </p>
    </CardContent>
    <template v-else>
      <CardRows>
        <Row
          v-for="row in result.rows ?? []"
          :key="row.thing.id"
          :disabled="preview"
          @activate="router.push(`/things/${row.thing.id}`)"
        >
          <template #leading
            ><ThingThumb :name="row.thing.name" :cover="row.thing.cover" /></template
          >
          <span class="t-line t-strong">{{ row.thing.name }}</span>
          <template #trailing>
            <span class="t-mono t-row__trailing">{{ rowValueText(row, unit) }}</span>
          </template>
        </Row>
      </CardRows>
      <CardContent v-if="result.others">
        <p class="t-empty">
          {{ thingsText(result.others) }}
          priced in another currency, not ranked.
        </p>
      </CardContent>
    </template>
  </Card>
</template>

<style scoped>
.t-dash-list__big {
  margin: 0;
  font-size: 20px;
  font-weight: 650;
  line-height: 1.3;
}
.t-dash-list__word {
  color: var(--color-text-muted);
  font-size: 14px;
  font-weight: 500;
}
/* €1,240 · $320: an amount never breaks, the list wraps between them. */
.t-dash-list__item {
  white-space: nowrap;
}
.t-dash-list__item + .t-dash-list__item::before {
  content: ' · ';
  color: var(--color-text-muted);
  font-weight: 400;
}
</style>
