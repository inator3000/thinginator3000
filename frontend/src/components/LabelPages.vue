<script setup lang="ts">
import { computed } from 'vue'
import { type LabelFormat, pageSize, paginate } from '../lib/labels'
import { fieldValuesOf, type LabelThing, labelContent } from '../lib/niimbot/content'
import type { LabelTemplateSpec } from '../lib/niimbot/templates'
import ThingLabel from './ThingLabel.vue'

// The labels laid out as they print: an A4 sheet's labels in its rows and
// columns from its margins, or a roll's labels each a page of its own size,
// each drawn with the template chosen. In millimetres, so the label page
// shows it and prints it alike.
const props = defineProps<{
  items: readonly LabelThing[]
  format: LabelFormat
  template: Pick<LabelTemplateSpec, 'size' | 'items'>
  urlOf: (item: LabelThing) => string
  /** The class fields of Things whose rows came without them, read for a template that names fields. */
  fields?: ReadonlyMap<string, Record<string, string>>
}>()

const pages = computed(() =>
  paginate(
    props.items.map((item) => ({
      id: item.id,
      content: labelContent(
        item,
        props.urlOf(item),
        props.fields?.get(item.id) ?? fieldValuesOf(item),
      ),
    })),
    props.format,
  ),
)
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
        :content="item.content"
        :template="template"
        :format="format"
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
