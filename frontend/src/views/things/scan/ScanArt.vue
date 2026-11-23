<script setup lang="ts">
// A small line drawing for Scan's camera problems, in the theme's own
// colours: a label's QR code in a viewfinder with a closed padlock
// (`blocked`), a laptop and a phone (`none`: scan on the phone).
defineProps<{ kind: 'blocked' | 'none'; size?: number }>()
</script>

<template>
  <svg
    class="t-scan-art"
    :width="size ?? 120"
    :height="size ?? 120"
    viewBox="0 0 120 120"
    fill="none"
    aria-hidden="true"
  >
    <template v-if="kind === 'blocked'">
      <!-- The viewfinder's corners. -->
      <path
        d="M18 38V24a6 6 0 0 1 6-6h14M82 18h14a6 6 0 0 1 6 6v14M102 82v14a6 6 0 0 1-6 6H82M38 102H24a6 6 0 0 1-6-6V82"
        class="t-scan-art__line"
        stroke-width="4"
        stroke-linecap="round"
      />
      <!-- A label's code: three finder squares and some modules. -->
      <g class="t-scan-art__dim">
        <rect
          x="36"
          y="36"
          width="16"
          height="16"
          rx="2"
          stroke-width="4"
          class="t-scan-art__stroke"
        />
        <rect
          x="68"
          y="36"
          width="16"
          height="16"
          rx="2"
          stroke-width="4"
          class="t-scan-art__stroke"
        />
        <rect
          x="36"
          y="68"
          width="16"
          height="16"
          rx="2"
          stroke-width="4"
          class="t-scan-art__stroke"
        />
        <rect x="68" y="68" width="6" height="6" rx="1" class="t-scan-art__fill" />
        <rect x="78" y="72" width="6" height="6" rx="1" class="t-scan-art__fill" />
        <rect x="70" y="78" width="6" height="6" rx="1" class="t-scan-art__fill" />
        <rect x="58" y="58" width="5" height="5" rx="1" class="t-scan-art__fill" />
      </g>
      <g>
        <circle cx="86" cy="86" r="22" class="t-scan-art__badge" />
        <rect x="76" y="84" width="20" height="14" rx="3" class="t-scan-art__badge-ink" />
        <path
          d="M80 84v-4a6 6 0 0 1 12 0v4"
          class="t-scan-art__badge-line"
          stroke-width="3.5"
          stroke-linecap="round"
        />
      </g>
    </template>
    <template v-else>
      <!-- A laptop, no camera; beside it a phone with the code. -->
      <rect x="10" y="30" width="66" height="44" rx="5" class="t-scan-art__line" stroke-width="4" />
      <path d="M4 84h78" class="t-scan-art__line" stroke-width="4" stroke-linecap="round" />
      <rect
        x="78"
        y="40"
        width="34"
        height="62"
        rx="7"
        class="t-scan-art__phone"
        stroke-width="4"
      />
      <rect
        x="86"
        y="52"
        width="18"
        height="18"
        rx="2"
        class="t-scan-art__fill t-scan-art__brand"
      />
      <path d="M90 90h10" class="t-scan-art__phone" stroke-width="4" stroke-linecap="round" />
      <path
        d="M30 52h26M30 60h18"
        class="t-scan-art__dim-line"
        stroke-width="4"
        stroke-linecap="round"
      />
    </template>
  </svg>
</template>

<style scoped>
.t-scan-art {
  display: block;
  flex: none;
}
.t-scan-art__line,
.t-scan-art__stroke {
  stroke: var(--color-text-muted);
}
.t-scan-art__fill {
  fill: var(--color-text);
}
.t-scan-art__dim {
  opacity: 0.35;
}
.t-scan-art__dim-line {
  stroke: var(--color-border-strong);
}
.t-scan-art__brand {
  fill: var(--color-brand);
}
.t-scan-art__phone {
  stroke: var(--color-text);
}
.t-scan-art__badge {
  fill: var(--color-warning);
}
.t-scan-art__badge-ink {
  fill: var(--color-bg);
}
.t-scan-art__badge-line {
  stroke: var(--color-bg);
}
</style>
