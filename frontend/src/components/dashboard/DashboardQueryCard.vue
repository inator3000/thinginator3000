<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardAction,
  CardContent,
  CardEmpty,
  CardHeader,
  CardRows,
  IconGlyph,
  icons,
  Row,
} from '@inator3000/ui-kit/v2'
import type { DashboardCardResult } from '../../api/contracts'
import {
  type Aggregate,
  isFormat,
  moneyLines,
  numberText,
  rowValueText,
  thingsLink,
  thingsText,
  valuedText,
} from '../../lib/dashboard'
import ThingThumb from '../ThingThumb.vue'
import DashboardFormatCard from './DashboardFormatCard.vue'

// A card of the Things a search finds: counted ("9 things"), added up
// ("€1,240 total", a line per currency), averaged ("avg RAM 64 GB"), the
// largest of them by a field, or the first of them in the search's own sort
// (rows), as the server computed them, or in a built-in card's format
// (DashboardFormatCard). With click-through the header opens the search on
// the Things page.
const props = defineProps<{
  title: string
  query: string
  aggregate: Aggregate
  // Its own header icon (a name of the kit's icons or one emoji); none, or a name the kit lacks: the magnifier.
  icon?: string | null
  // `price`, or a number field as `class.field`.
  field?: string | null
  fieldLabel?: string | null
  unit?: string | null
  result: DashboardCardResult
  clickThrough?: boolean
  // In the card's dialog: its open link as the saved card has it, inert, and no row opens.
  preview?: boolean
  // In Customize: the slot's bar carries the title, so no header of its own.
  customizing?: boolean
  // The member may change the card: a search or field that no longer reads offers Edit.
  editable?: boolean
  // The member may change the workspace's Things (a format's Done, New class).
  canEdit?: boolean
}>()
const emit = defineEmits<{ edit: []; changed: [] }>()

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
// A list named in the search gone (list:"Name"), a mistyped search, a field deleted: the card is fixed by editing it.
const fixable = computed(
  () =>
    props.editable &&
    !props.preview &&
    !props.customizing &&
    (props.result.error === 'query' || props.result.error === 'field'),
)
const counted = computed(() => valuedText(props.result, price.value))
const empty = computed(() => {
  const result = props.result
  if (result.error === 'query') {
    return `Its search no longer reads (${result.message ?? 'a part of it'}): edit the card to fix it.`
  }
  if (result.error === 'field') return 'Its field is gone: edit the card to pick another.'
  if (result.error === 'slow') return 'This one took too long: it shows again on the next visit.'
  if (props.aggregate === 'rows' && !result.rows?.length) return 'Its search finds nothing yet.'
  if (props.aggregate === 'top' && !result.rows?.length) {
    return result.others
      ? `None priced in the default currency (${thingsText(result.others)} in others).`
      : 'None of its things has a value yet.'
  }
  if ((props.aggregate === 'sum' || props.aggregate === 'avg') && !result.valued) {
    return result.things ? 'None of its things has a value yet.' : 'Its search finds nothing yet.'
  }
  return ''
})
</script>

<template>
  <DashboardFormatCard
    v-if="isFormat(aggregate)"
    :title="title"
    :query="query"
    :format="aggregate"
    :icon="icon"
    :result="result"
    :click-through="clickThrough"
    :preview="preview"
    :customizing="customizing"
    :can-edit="canEdit"
    :editable="editable"
    @edit="emit('edit')"
    @changed="emit('changed')"
  />
  <Card v-else class="t-dash-list">
    <CardHeader v-if="!customizing" :title="title" :hint="hint">
      <template #icon><IconGlyph :value="icon" fallback="search" /></template>
      <template v-if="clickThrough" #actions>
        <CardAction :label="`Open ${title}`" :to="thingsLink(query)" :inert="preview || undefined"
          ><icons.next /></CardAction
        >
      </template>
    </CardHeader>
    <CardEmpty v-if="empty" :interactive="false">{{ empty }}</CardEmpty>
    <CardContent v-if="fixable">
      <Button size="small" @click="emit('edit')">Edit card</Button>
    </CardContent>
    <CardContent v-else-if="aggregate === 'count'">
      <p class="t-dash-list__big t-num">{{ thingsText(result.things ?? 0) }}</p>
    </CardContent>
    <CardContent v-else-if="aggregate === 'sum' || aggregate === 'avg'">
      <p v-if="price" class="t-dash-list__big t-num">
        <span v-if="aggregate === 'avg'" class="t-dash-list__word">avg </span>
        <template v-for="(line, index) in lines" :key="index"
          ><span v-if="index" class="t-dash-list__sep">&nbsp;· </span
          ><span class="t-dash-list__item">{{ line }}</span></template
        >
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
          <template v-if="aggregate === 'top'" #trailing>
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
/* €1,240 · $320: an amount never breaks, the list wraps between them, after
   the dot (the separator is text of its own: inside a nowrap amount it left
   the line nowhere to break). */
.t-dash-list__item {
  white-space: nowrap;
}
.t-dash-list__sep {
  color: var(--color-text-muted);
  font-weight: 400;
}
</style>
