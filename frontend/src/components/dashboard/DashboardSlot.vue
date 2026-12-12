<script setup lang="ts">
import { ActionMenu, type ActionMenuOption, Button, Icon } from '@inator3000/ui-kit/v2'
import type { DashboardCard } from '../../api/contracts'
import { cardTitle } from '../../lib/dashboard'
import DashboardChartCard from './DashboardChartCard.vue'
import DashboardGroupCard from './DashboardGroupCard.vue'
import DashboardQueryCard from './DashboardQueryCard.vue'

// One card on the dashboard, and in Customize its bar: the drag handle,
// up and down, to the other column, across the row or back, edit, and a ⋮
// with hide, duplicate and (apart, below a line) remove. The card itself is
// inert there. The rarer tools went into the ⋮ so the title has room
// beside the rest: with all eight on the bar the narrow column and a phone
// left it some 40px ("Wh…").
defineProps<{
  card: DashboardCard
  // The member may change the workspace's Things (Maintenance due's Done).
  canEdit: boolean
  // The member may change this dashboard's cards.
  canChange?: boolean
  customizing: boolean
  // Laid across the row: a group shows its tiles four abreast.
  wide: boolean
  canUp?: boolean
  canDown?: boolean
  hintId?: string
}>()
const emit = defineEmits<{
  step: [by: -1 | 1, event: Event]
  column: [event: Event]
  span: [event: Event]
  handleKey: [event: KeyboardEvent]
  edit: []
  duplicate: []
  remove: []
  hide: []
  changed: []
}>()

const MORE: ActionMenuOption[] = [
  { key: 'hide', label: 'Hide' },
  { key: 'duplicate', label: 'Duplicate' },
  { type: 'divider', key: 'before-remove' },
  { key: 'remove', label: 'Remove', tone: 'danger' },
]
function more(key: string | number) {
  if (key === 'hide') emit('hide')
  else if (key === 'duplicate') emit('duplicate')
  else if (key === 'remove') emit('remove')
}
</script>

<template>
  <div class="t-dash-slot" :data-card="card.key" :class="{ 't-dash-slot--editing': customizing }">
    <div v-if="customizing" class="t-dash-slot__bar">
      <button
        type="button"
        class="t-dash-slot__handle ik-reorder-handle"
        :aria-label="`Move ${cardTitle(card)}`"
        aria-roledescription="drag handle"
        :aria-describedby="hintId"
        title="Drag, or press the arrows, to move"
        data-control="handle"
        @keydown="emit('handleKey', $event)"
      >
        <Icon name="drag" :size="18" />
      </button>
      <span class="t-dash-slot__title" :title="cardTitle(card)">{{ cardTitle(card) }}</span>
      <span class="t-dash-slot__tools">
        <Button
          size="small"
          variant="quiet"
          icon-only
          :disabled="!canUp"
          :aria-label="`Move ${cardTitle(card)} up`"
          data-control="up"
          @click="emit('step', -1, $event)"
          ><template #icon><Icon name="up" :size="16" /></template></Button
        >
        <Button
          size="small"
          variant="quiet"
          icon-only
          :disabled="!canDown"
          :aria-label="`Move ${cardTitle(card)} down`"
          data-control="down"
          @click="emit('step', 1, $event)"
          ><template #icon><Icon name="down" :size="16" /></template></Button
        >
        <Button
          v-if="card.span === 'column'"
          size="small"
          variant="quiet"
          icon-only
          :aria-label="
            card.column === 'wide'
              ? `Move ${cardTitle(card)} to the narrow column`
              : `Move ${cardTitle(card)} to the wide column`
          "
          data-control="column"
          @click="emit('column', $event)"
          ><template #icon
            ><Icon :name="card.column === 'wide' ? 'forward' : 'back'" :size="16" /></template
          ></Button
        >
        <Button
          size="small"
          variant="quiet"
          icon-only
          :aria-pressed="card.span === 'row'"
          :aria-label="`${cardTitle(card)} across the row`"
          data-control="span"
          @click="emit('span', $event)"
          ><template #icon><Icon name="expand" :size="16" /></template></Button
        >
        <Button
          size="small"
          variant="quiet"
          icon-only
          :aria-label="`Edit ${cardTitle(card)}`"
          data-control="edit"
          @click="emit('edit')"
          ><template #icon><Icon name="edit" :size="16" /></template></Button
        >
        <ActionMenu
          :options="MORE"
          :aria-label="`More for ${cardTitle(card)}`"
          variant="quiet"
          size="small"
          data-control="more"
          @select="more"
        />
      </span>
    </div>
    <div class="t-dash-slot__body" :inert="customizing || undefined">
      <DashboardGroupCard
        v-if="card.kind === 'group'"
        :title="card.title"
        :icon="card.icon"
        :tiles="card.tiles ?? []"
        :click-through="card.click_through"
        :wide="wide"
        :customizing="customizing"
      />
      <DashboardQueryCard
        v-else-if="card.kind === 'query' && card.aggregate && card.result"
        :title="cardTitle(card)"
        :icon="card.icon"
        :query="card.query ?? ''"
        :aggregate="card.aggregate"
        :field="card.field"
        :field-label="card.field_label"
        :unit="card.unit"
        :result="card.result"
        :click-through="card.click_through"
        :customizing="customizing"
        :editable="canChange"
        :can-edit="canEdit"
        @edit="emit('edit')"
        @changed="emit('changed')"
      />
      <DashboardChartCard
        v-else-if="card.kind === 'chart' && card.chart && card.chart_by && card.chart_step"
        :title="cardTitle(card)"
        :icon="card.icon"
        :query="card.query ?? ''"
        :by="card.chart_by"
        :step="card.chart_step"
        :chart="card.chart"
        :field="card.field"
        :field-label="card.field_label"
        :unit="card.unit"
        :click-through="card.click_through"
        :customizing="customizing"
        :editable="canChange"
        @edit="emit('edit')"
      />
    </div>
  </div>
</template>

<style scoped>
.t-dash-slot {
  min-width: 0;
}
/* One track no wider than the frame: an auto track grew to its content's
   least width (the Classes bars') and pushed the bar and card past it. */
.t-dash-slot--editing {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  padding: 6px;
  border: 1px dashed var(--color-border);
  border-radius: 14px;
  background: var(--color-surface-1);
}
.t-dash-slot--editing .t-dash-slot__body {
  pointer-events: none;
  opacity: 0.85;
}
/* The tools keep the title's row at every width; the title gives way: two
   lines beside them, then cut with an ellipsis (its whole name on hover). */
.t-dash-slot__bar {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.t-dash-slot__title {
  display: -webkit-box;
  flex: 1 1 0;
  min-width: 0;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  font-weight: 600;
  line-height: 1.3;
  overflow-wrap: anywhere;
}
.t-dash-slot__tools {
  display: inline-flex;
  justify-content: flex-end;
  gap: 2px;
}
.t-dash-slot__handle {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  padding: 0;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--color-text-muted);
  cursor: grab;
  touch-action: none;
}
.t-dash-slot__handle:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 1px;
}
</style>
