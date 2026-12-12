<!--
  ThingBackdrop.vue — the sign-in and create-account backdrop: a faint
  field of everything you own and where it is (taped boxes,
  tags, location pins, keys) in the kit's AuthBackdrop
  frame, which owns the glow, the tilt and strength of the field, the vignette
  and the phone rule. Strokes are currentColor, the app's brand.
-->
<script setup lang="ts">
import { AuthBackdrop } from '@inator3000/ui-kit/v2'

// Line glyphs on a 64-unit square.
const glyphs = [
  // box with tape
  'M10 22 32 10l22 12v26L32 60 10 48z M10 22l22 12 22-12 M32 34v26 M21 16l22 12v9',
  // tag
  'M8 31 30 9h24v24L32 55a4 4 0 0 1-6 0L8 37a4 4 0 0 1 0-6z M43 19a4 4 0 1 0 8 0a4 4 0 1 0-8 0',
  // location pin
  'M32 60S14 42 14 28a18 18 0 0 1 36 0c0 14-18 32-18 32z M25 28a7 7 0 1 0 14 0a7 7 0 1 0-14 0',
  // key
  'M10 44a10 10 0 1 0 20 0a10 10 0 1 0-20 0 M27 37 54 10 M46 18l6 6 M39 25l5 5',
]

// 30 cells: 6 × 5 on a computer, 4 × 8 on a phone. The order puts no glyph
// next to or straight under itself in either grid, and every kind in every
// column.
const cells = Array.from(
  { length: 30 },
  (_, cell) => glyphs[(2 * cell + Math.floor(cell / 4)) % glyphs.length],
)
</script>

<template>
  <AuthBackdrop>
    <div class="thing-backdrop" data-testid="thing-backdrop">
      <svg v-for="(glyph, cell) in cells" :key="cell" viewBox="0 0 64 64"><path :d="glyph" /></svg>
    </div>
  </AuthBackdrop>
</template>

<style scoped>
.thing-backdrop {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  grid-template-rows: repeat(5, 1fr);
  place-items: center;
}

.thing-backdrop svg {
  width: clamp(46px, 6vw, 84px);
  aspect-ratio: 1;
  overflow: visible;
  fill: none;
  stroke: currentColor;
  stroke-width: 3;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.thing-backdrop path {
  vector-effect: non-scaling-stroke;
}

@media (max-width: 640px) {
  .thing-backdrop {
    grid-template-columns: repeat(4, 1fr);
    grid-template-rows: repeat(8, 1fr);
  }
}
</style>
