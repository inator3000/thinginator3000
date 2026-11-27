<script setup lang="ts">
import { computed } from 'vue'
import { qrMatrix, qrPath } from '@inator/ui-kit/codes'
import { LABEL_INSET, labelArea, type LabelFormat } from '../lib/labels'
import { fitText, fontFace, type LabelContent, type TextMeasure } from '../lib/niimbot/label'
import {
  fillFields,
  LINE_HEIGHT,
  type LabelTemplateSpec,
  MM_PER_PT,
  type TemplateItem,
} from '../lib/niimbot/templates'
import { useLabelFonts } from '../lib/niimbot/labelFonts'

// One printed label of a sheet or a label maker's roll: the Thing drawn with
// a label template (templates.ts), as an SVG in the template's millimetres
// (hundredths of them),
// scaled to the label inside its blank edge and in its middle. Drawn, not
// printed dot by dot: its code and words stay sharp at any printer's
// resolution. The text is fitted as a Niimbot label's is (label.ts's
// fitText: wrapped, smaller where it may shrink, then cut with "…"), but
// down to {@link SMALLEST_PT} as printed rather than to half: paper is read
// close, and a code cut short is no code. Each item is clipped to its own
// box, so nothing reaches past it.
const props = defineProps<{
  content: LabelContent
  template: Pick<LabelTemplateSpec, 'size' | 'items'>
  format: LabelFormat
}>()

interface QrPart {
  kind: 'qr'
  x: number
  y: number
  size: number
  side: number
  path: string
}
interface TextPart {
  kind: 'text'
  x: number
  y: number
  w: number
  h: number
  size: number
  weight: number
  family: string
  anchor: 'start' | 'middle' | 'end'
  at: number
  lines: { text: string; y: number }[]
}
interface BoxPart {
  kind: 'box'
  x: number
  y: number
  w: number
  h: number
}
interface StrokePart {
  kind: 'stroke'
  x1: number
  y1: number
  x2: number
  y2: number
  width: number
}
type Part = QrPart | TextPart | BoxPart | StrokePart

// Words are measured in dots of a fine printer, as a Niimbot label's are in
// its own: the same fitting, in finer steps.
const DOTS_PER_MM = 600 / 25.4
// The drawing's units: a hundredth of a millimetre, so its words are laid
// out at a font size of a few hundred, not of 2 or 3 (where a browser rounds
// each letter's advance and the words come out wider than measured).
const U = 100
const ANCHORS = { left: 'start', center: 'middle', right: 'end' } as const
/** The smallest text a label is printed with before its words are cut with "…", in points. */
const SMALLEST_PT = 5

let measure: TextMeasure | null = null
/** A canvas's measure; a rough one (glyphs ~0.6 em) where the browser draws no canvas. */
function measurer(): TextMeasure {
  if (measure) return measure
  const context =
    typeof document === 'undefined' ? null : document.createElement('canvas').getContext('2d')
  if (context) return (measure = context)
  let px = 10
  measure = {
    get font() {
      return `${px}px sans-serif`
    },
    set font(value: string) {
      px = Number(/([\d.]+)px/.exec(value)?.[1] ?? 10)
    },
    measureText: (text: string) => ({ width: text.length * px * 0.6 }) as TextMetrics,
  }
  return measure
}

const fontsReady = useLabelFonts()
const parts = computed<Part[]>(() => {
  // Fitted again once the labels' fonts are there.
  void fontsReady.value
  const { size, items } = props.template
  // How much larger the template prints than it is drawn (scaled to the label inside its blank edge).
  const area = labelArea(props.format)
  const scale = Math.min(area.along / size.along, area.across / size.across)
  const smallest = (SMALLEST_PT * MM_PER_PT * U) / scale
  const out: Part[] = []
  for (const item of scaled(items)) {
    if (item.kind === 'qrcode') {
      if (!props.content.url || item.size <= 0) continue
      const code = qrMatrix(props.content.url)
      // One light module round it, as on a Niimbot label.
      out.push({
        kind: 'qr',
        x: item.x,
        y: item.y,
        size: item.size,
        side: code.size + 2,
        path: qrPath(code, 1),
      })
    } else if (item.kind === 'text') {
      const text = fillFields(item.text, props.content).trim()
      if (!text) continue
      const w = item.width ?? size.along * U - item.x
      const em = item.font * MM_PER_PT * U
      const h = item.lines * em * LINE_HEIGHT
      const dots = DOTS_PER_MM / U
      const fitted = fitText(measurer(), item, text, w * dots, em * dots, smallest * dots)
      const font = fitted.size / dots
      const line = font * LINE_HEIGHT
      const block = fitted.lines.length * line
      const offset =
        item.valign === 'middle' ? (h - block) / 2 : item.valign === 'bottom' ? h - block : 0
      const face = fontFace(item)
      out.push({
        kind: 'text',
        x: item.x,
        y: item.y,
        w,
        h,
        size: font,
        weight: face.weight,
        family: face.family,
        anchor: ANCHORS[item.align],
        at: item.align === 'left' ? 0 : item.align === 'center' ? w / 2 : w,
        lines: fitted.lines.map((one, index) => ({ text: one, y: offset + (index + 0.5) * line })),
      })
    } else if (item.kind === 'line') {
      const { x1, y1, x2, y2, width } = item
      // Straight across or down: a filled bar, as the printer draws it.
      if (y1 === y2)
        out.push({
          kind: 'box',
          x: Math.min(x1, x2),
          y: y1 - width / 2,
          w: Math.abs(x2 - x1),
          h: width,
        })
      else if (x1 === x2)
        out.push({
          kind: 'box',
          x: x1 - width / 2,
          y: Math.min(y1, y2),
          w: width,
          h: Math.abs(y2 - y1),
        })
      else out.push({ kind: 'stroke', x1, y1, x2, y2, width })
    } else if (item.fill) {
      out.push({ kind: 'box', x: item.x, y: item.y, w: item.w, h: item.h })
    } else {
      // The border inside the box, as the printer draws it.
      const { x, y, w, h, width: s } = item
      out.push(
        { kind: 'box', x, y, w, h: s },
        { kind: 'box', x, y: y + h - s, w, h: s },
        { kind: 'box', x, y, w: s, h },
        { kind: 'box', x: x + w - s, y, w: s, h },
      )
    }
  }
  return out
})

/** The items in the drawing's units. */
function scaled(items: readonly TemplateItem[]): TemplateItem[] {
  return items.map((item) => {
    switch (item.kind) {
      case 'qrcode':
        return { ...item, x: item.x * U, y: item.y * U, size: item.size * U }
      case 'text':
        return {
          ...item,
          x: item.x * U,
          y: item.y * U,
          width: item.width === null ? null : item.width * U,
        }
      case 'line':
        return {
          ...item,
          x1: item.x1 * U,
          y1: item.y1 * U,
          x2: item.x2 * U,
          y2: item.y2 * U,
          width: item.width * U,
        }
      case 'rect':
        return {
          ...item,
          x: item.x * U,
          y: item.y * U,
          w: item.w * U,
          h: item.h * U,
          width: item.width * U,
        }
    }
  })
}

const viewBox = computed(
  () => `0 0 ${props.template.size.along * U} ${props.template.size.across * U}`,
)
const style = computed(() => ({
  width: `${props.format.width}mm`,
  height: `${props.format.height}mm`,
  padding: `${LABEL_INSET}mm`,
}))
</script>

<template>
  <div class="t-label" :style="style">
    <svg
      class="t-label__art"
      :viewBox="viewBox"
      preserveAspectRatio="xMidYMid meet"
      xmlns="http://www.w3.org/2000/svg"
    >
      <template v-for="(part, index) in parts" :key="index">
        <svg
          v-if="part.kind === 'qr'"
          :x="part.x"
          :y="part.y"
          :width="part.size"
          :height="part.size"
          :viewBox="`0 0 ${part.side} ${part.side}`"
          role="img"
          :aria-label="`QR code of ${content.name}`"
          shape-rendering="crispEdges"
        >
          <rect :width="part.side" :height="part.side" fill="#fff" />
          <path :d="part.path" fill="#000" />
        </svg>
        <svg
          v-else-if="part.kind === 'text'"
          class="t-label__text"
          :x="part.x"
          :y="part.y"
          :width="part.w"
          :height="part.h"
          overflow="hidden"
        >
          <text
            :font-size="part.size"
            :font-weight="part.weight"
            :font-family="part.family"
            :text-anchor="part.anchor"
            dominant-baseline="central"
            text-rendering="geometricPrecision"
            fill="#000"
          >
            <tspan v-for="(one, at) in part.lines" :key="at" :x="part.at" :y="one.y">{{
              one.text
            }}</tspan>
          </text>
        </svg>
        <rect
          v-else-if="part.kind === 'box'"
          :x="part.x"
          :y="part.y"
          :width="part.w"
          :height="part.h"
          fill="#000"
        />
        <line
          v-else
          :x1="part.x1"
          :y1="part.y1"
          :x2="part.x2"
          :y2="part.y2"
          :stroke-width="part.width"
          stroke="#000"
        />
      </template>
    </svg>
  </div>
</template>

<style scoped>
.t-label {
  box-sizing: border-box;
  overflow: hidden;
  background: #fff;
  color: #000;
  /* The words as they were measured: nothing the page's text has. */
  font-feature-settings: normal;
  font-variation-settings: normal;
  letter-spacing: normal;
  word-spacing: normal;
}
.t-label__art {
  display: block;
  width: 100%;
  height: 100%;
}
</style>
