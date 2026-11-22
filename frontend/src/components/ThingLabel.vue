<script setup lang="ts">
import { computed } from 'vue'
import { QrCode } from '@inator/ui-kit/codes'
import '@inator/ui-kit/codes.css'
import type { LabelFormat } from '../lib/labels'

// One printed label: the Thing's QR code at its left, as tall as the label
// allows, and at its right the name (two lines at most), its label number in
// bold, and where it lives (one line, cut at the end). Measured in
// millimetres from the label's own height, so it is the same on screen and
// on paper, and nothing ever reaches past the label's edge.
const props = defineProps<{
  name: string
  assetLabel?: string | null
  /** The places it is in, outermost first. */
  path?: readonly { name: string }[]
  url: string
  format: LabelFormat
  showPath?: boolean
}>()

const where = computed(() => (props.path ?? []).map((step) => step.name).join(' › '))
const style = computed(() => ({
  width: `${props.format.width}mm`,
  height: `${props.format.height}mm`,
  '--label-h': `${props.format.height}mm`,
}))
</script>

<template>
  <div class="t-label" :style="style">
    <div class="t-label__code"
      ><QrCode :value="url" :quiet="2" :label="`QR code of ${name}`" /></div
    >
    <div class="t-label__text">
      <div class="t-label__name">{{ name }}</div>
      <div v-if="assetLabel" class="t-label__number">{{ assetLabel }}</div>
      <div v-if="showPath && where" class="t-label__path">{{ where }}</div>
    </div>
  </div>
</template>

<style scoped>
/* Inside a label's edge a printer's margin of 1.5mm stays blank; the code's
   own quiet zone (2 modules) adds to it. */
.t-label {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  gap: 1.5mm;
  padding: 1.5mm;
  overflow: hidden;
  background: #fff;
  color: #000;
  font-family: var(--inator-font-sans, system-ui, sans-serif);
  line-height: 1.15;
}
.t-label__code {
  flex: none;
  width: calc(var(--label-h) - 3mm);
  height: calc(var(--label-h) - 3mm);
}
.t-label__text {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 0.6mm;
  min-width: 0;
  overflow: hidden;
}
.t-label__name {
  display: -webkit-box;
  overflow: hidden;
  font-size: calc(var(--label-h) * 0.12);
  font-weight: 600;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}
.t-label__number {
  font-family: var(--inator-font-mono, ui-monospace, monospace);
  font-size: calc(var(--label-h) * 0.15);
  font-weight: 700;
  letter-spacing: 0.02em;
  white-space: nowrap;
}
.t-label__path {
  overflow: hidden;
  font-size: calc(var(--label-h) * 0.085);
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
