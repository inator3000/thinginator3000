<script setup lang="ts">
import { computed } from 'vue'
import { CardHeader, IconGlyph, MetricCard, MetricGrid, resolveIcon } from '@inator/ui-kit/v2'
import type { DashboardTile } from '../../api/contracts'
import { thingsLink, tileMeta, tileValue } from '../../lib/dashboard'

// A group card: tiles, each the figure of its own search (Counts is one,
// without a title). With click-through a tile opens its search on the
// Things page.
const props = defineProps<{
  title?: string | null
  // Its own header icon, beside the title; a group draws none of its own.
  icon?: string | null
  tiles: DashboardTile[]
  clickThrough: boolean
  // Across the row: up to four tiles side by side; in a column, two.
  wide: boolean
  // In Customize: the slot's bar carries the title, and nothing opens.
  customizing?: boolean
}>()

const columns = computed(() => Math.min(props.wide ? 4 : 2, Math.max(1, props.tiles.length)))
</script>

<template>
  <section class="t-dash-group">
    <CardHeader v-if="title && !customizing" :title="title">
      <template v-if="resolveIcon(icon)" #icon><IconGlyph :value="icon" /></template>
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
</style>
