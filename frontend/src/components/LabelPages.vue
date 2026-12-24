<script setup lang="ts">
import { computed } from 'vue'
import { type LabelFormat, pageSize, paginate } from '../lib/labels'
import { fieldValuesOf, type LabelThing, labelContent, slotsOnLabels } from '../lib/niimbot/content'
import { type LabelTemplateSpec, repeatOf } from '../lib/niimbot/templates'
import ThingLabel from './ThingLabel.vue'

// The labels laid out as they print: an A4 sheet's labels in its rows and
// columns from its margins, or a roll's labels each a page of its own size,
// each drawn with the template chosen. In millimetres, so the label page
// shows it and prints it alike. A template of several Things a label
// ("3 per label") puts as many in each label, a slot each; a custom label
// has its label to itself, each of its copies one.
const props = defineProps<{
  items: readonly LabelThing[]
  format: LabelFormat
  template: Pick<LabelTemplateSpec, 'size' | 'items' | 'repeat'>
  urlOf: (item: LabelThing) => string
  /** The class fields of Things whose rows came without them, read for a template that names fields. */
  fields?: ReadonlyMap<string, Record<string, string>>
}>()

const pages = computed(() => {
  const repeat = repeatOf(props.template)
  const contentOf = (item: LabelThing) =>
    labelContent(item, props.urlOf(item), props.fields?.get(item.id) ?? fieldValuesOf(item))
  const labels = slotsOnLabels(props.items, 1, repeat).map((slots, at) => ({
    // A Thing's own key for one a label; several a label, or a custom label's copies, its place.
    id: repeat === 1 && !slots[0]!.custom ? slots[0]!.id : `label-${at}`,
    custom: slots[0]?.custom,
    slots: slots.map((one) => (one && !one.custom ? contentOf(one) : null)),
  }))
  return paginate(labels, props.format)
})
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

// A hand-cut sheet's cut guides: a light grey hairline along every cut,
// on the line two labels share (in their blank edge, off what they hold),
// reaching a little into the margin so the first cut finds them. In
// hundredths of a millimetre, over the page.
const GUIDE_REACH = 3
const page = computed(() => pageSize(props.format))
function guidesOf(count: number) {
  const sheet = props.format.sheet
  if (!sheet?.cutGuides || !count) return []
  const { width, height } = props.format
  const rows = Math.ceil(count / sheet.cols)
  const right = sheet.left + sheet.cols * width
  const bottom = sheet.top + rows * height
  const lines: { x1: number; y1: number; x2: number; y2: number }[] = []
  for (let col = 0; col <= sheet.cols; col += 1) {
    const x = sheet.left + col * width
    lines.push({ x1: x, y1: sheet.top - GUIDE_REACH, x2: x, y2: bottom + GUIDE_REACH })
  }
  for (let row = 0; row <= rows; row += 1) {
    const y = sheet.top + row * height
    lines.push({ x1: sheet.left - GUIDE_REACH, y1: y, x2: right + GUIDE_REACH, y2: y })
  }
  return lines.map((one) => ({
    x1: one.x1 * 100,
    y1: one.y1 * 100,
    x2: one.x2 * 100,
    y2: one.y2 * 100,
  }))
}
</script>

<template>
  <div class="t-label-pages">
    <div
      v-for="(onPage, index) in pages"
      :key="index"
      class="t-label-page"
      :class="{ 't-label-page--sheet': !!format.sheet, 't-label-page--cut': !!format.sheet?.cutGuides }"
      :style="pageStyle"
    >
      <ThingLabel
        v-for="label in onPage"
        :key="label.id"
        :slots="label.slots"
        :custom="label.custom"
        :template="template"
        :format="format"
      />
      <svg
        v-if="format.sheet?.cutGuides"
        class="t-label-page__guides"
        :viewBox="`0 0 ${page.width * 100} ${page.height * 100}`"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        data-testid="cut-guides"
      >
        <line
          v-for="(line, at) in guidesOf(onPage.length)"
          :key="at"
          v-bind="line"
          stroke="#b4b4b4"
          stroke-width="10"
        />
      </svg>
    </div>
  </div>
</template>

<style scoped>
.t-label-page {
  position: relative;
  box-sizing: border-box;
  overflow: hidden;
  background: #fff;
}
.t-label-page--sheet {
  display: grid;
  align-content: start;
}
.t-label-page__guides {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
</style>
