<script setup lang="ts">
import { computed } from 'vue'
import {
  CardHeader,
  IconGlyph,
  iconLabel,
  MetricCard,
  MetricGrid,
  resolveIcon,
} from '@inator3000/ui-kit/v2'
import type { DashboardTile } from '../../api/contracts'
import { thingsLink, tileMeta, tileValue } from '../../lib/dashboard'

// A group card: tiles, each the figure of its own search (Counts is one,
// without a title). With click-through a tile opens its search on the
// Things page.
const props = defineProps<{
  title?: string | null
  // Its own header icon, beside the title, or the heading alone when there
  // is no title; a group draws none of its own.
  icon?: string | null
  tiles: DashboardTile[]
  clickThrough: boolean
  // Across the row: up to four tiles side by side; in a column, two.
  wide: boolean
  // In Customize: the slot's bar carries the title, and nothing opens.
  customizing?: boolean
}>()

const columns = computed(() => Math.min(props.wide ? 4 : 2, Math.max(1, props.tiles.length)))
const ownIcon = computed(() => resolveIcon(props.icon))
// Without a title the icon is the heading; the glyph is hidden from a screen
// reader, so the heading says what it is ("Tools", "🔧").
const spoken = computed(() => {
  const own = ownIcon.value
  if (props.title || !own) return null
  return own.kind === 'icon' ? iconLabel(own.name) : own.text
})
</script>

<template>
  <section class="t-dash-group">
    <CardHeader v-if="(title || ownIcon) && !customizing" :title="title ?? undefined">
      <template v-if="ownIcon" #icon><IconGlyph :value="icon" /></template>
      <template v-if="spoken" #title
        ><span class="t-dash-group__spoken">{{ spoken }}</span></template
      >
    </CardHeader>
    <MetricGrid :columns="columns">
      <MetricCard
        v-for="tile in tiles"
        :key="tile.id"
        :label="tile.label"
        :value="tileValue(tile)"
        :tone="tile.tone ?? undefined"
        :to="clickThrough && !customizing ? thingsLink(tile.query) : undefined"
        compact
      >
        <template #meta>{{ tileMeta(tile) }}</template>
      </MetricCard>
    </MetricGrid>
  </section>
</template>

<style scoped>
.t-dash-group {
  display: grid;
  gap: 8px;
}

.t-dash-group__spoken {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
