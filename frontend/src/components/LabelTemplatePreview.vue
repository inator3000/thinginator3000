<script setup lang="ts">
import { computed, useTemplateRef, watchEffect } from 'vue'
import { type Bitmap, bitmapPixels } from '../lib/niimbot/label'

// A label's dots as they print, one canvas pixel a printer dot, drawn
// square (never blurred) at one CSS pixel a dot, less where it would not fit;
// `compact`, a list's thumbnail 48 px high (less where it would not fit),
// its sides as the label's.
const props = defineProps<{ bitmap: Bitmap; label: string; compact?: boolean }>()

const style = computed(() => ({ '--dots': props.bitmap.width }))

const canvas = useTemplateRef<HTMLCanvasElement>('canvas')
watchEffect(() => {
  const element = canvas.value
  if (!element) return
  const { bitmap } = props
  element.width = bitmap.width
  element.height = bitmap.height
  element
    .getContext('2d')
    ?.putImageData(new ImageData(bitmapPixels(bitmap), bitmap.width, bitmap.height), 0, 0)
})
</script>

<template>
  <canvas
    ref="canvas"
    class="t-label-dots"
    :class="{ 't-label-dots--compact': compact }"
    :style="style"
    role="img"
    :aria-label="label"
    :data-bitmap="bitmap.width + 'x' + bitmap.height"
  />
</template>

<style scoped>
.t-label-dots {
  width: min(calc(var(--dots) * 1px), 100%);
  height: auto;
  border-radius: 6px;
  background: #fff;
  box-shadow:
    0 0 0 1px rgb(0 0 0 / 0.1),
    0 1px 4px rgb(0 0 0 / 0.12);
  image-rendering: pixelated;
}
/* A list's thumbnail: shrunk, so smoothed rather than dots dropped. */
.t-label-dots--compact {
  width: auto;
  max-width: 100%;
  max-height: 48px;
  border-radius: 3px;
  box-shadow: 0 0 0 1px rgb(0 0 0 / 0.14);
  image-rendering: auto;
}
</style>
