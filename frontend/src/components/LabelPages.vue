<script setup lang="ts">
import { computed } from 'vue'
import { type LabelFormat, pageSize, paginate } from '../lib/labels'
import ThingLabel from './ThingLabel.vue'

export interface LabelItem {
  id: string
  name: string
  asset_label?: string | null
  path?: readonly { name: string }[]
}

// The labels laid out as they print: an A4 sheet's labels in its rows and
// columns from its margins, or a roll's labels each a page of its own size.
// In millimetres, so the label page shows it and prints it alike.
const props = defineProps<{
  items: readonly LabelItem[]
  format: LabelFormat
  showPath: boolean
  urlOf: (item: LabelItem) => string
}>()

const pages = computed(() => paginate(props.items, props.format))
const pageStyle = computed(() => {
  const size = pageSize(props.format)
  const sheet = props.format.sheet
  return {
    width: `${size.width}mm`,
    height: `${size.height}mm`,
    ...(sheet
      ? {
          paddingTop: `${sheet.top}mm`,
          paddingLeft: `${sheet.left}mm`,
          gridTemplateColumns: `repeat(${sheet.cols}, ${props.format.width}mm)`,
          gridAutoRows: `${props.format.height}mm`,
          columnGap: `${sheet.gapX}mm`,
          rowGap: `${sheet.gapY}mm`,
        }
      : {}),
  }
})
</script>

<template>
  <div class="t-label-pages">
    <div
      v-for="(page, index) in pages"
      :key="index"
      class="t-label-page"
      :class="{ 't-label-page--sheet': !!format.sheet }"
      :style="pageStyle"
    >
      <ThingLabel
        v-for="item in page"
        :key="item.id"
        :name="item.name"
        :asset-label="item.asset_label"
        :path="item.path"
        :url="urlOf(item)"
        :format="format"
        :show-path="showPath"
      />
    </div>
  </div>
</template>

<style scoped>
.t-label-page {
  box-sizing: border-box;
  overflow: hidden;
  background: #fff;
}
.t-label-page--sheet {
  display: grid;
  align-content: start;
}
</style>
