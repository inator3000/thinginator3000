<script setup lang="ts">
import { Icon } from '@inator/ui-kit/v2'
import { CloudUploadOutline } from '@vicons/ionicons5'

// Laid over a card while files are dragged over the page: the card takes them,
// stronger under the pointer; a full card says so, quietly. Kit-worthy, with
// `usePageFileDrop`.
defineProps<{ label: string; hover: boolean; full?: boolean }>()
</script>

<template>
  <div
    class="t-drop-hint"
    :class="{ 't-drop-hint--hover': hover && !full, 't-drop-hint--full': full }"
    aria-hidden="true"
  >
    <span class="t-drop-hint__label"
      ><Icon :size="16"><CloudUploadOutline /></Icon>{{ label }}</span
    >
  </div>
</template>

<style scoped>
.t-drop-hint {
  position: absolute;
  inset: 0;
  z-index: 2;
  display: grid;
  place-items: center;
  border: 2px dashed color-mix(in srgb, var(--color-brand) 55%, transparent);
  border-radius: inherit;
  background: color-mix(in srgb, var(--color-surface-1) 78%, transparent);
  pointer-events: none;
  animation: t-drop-hint-in 0.12s ease-out;
}
.t-drop-hint--hover {
  border-style: solid;
  border-color: var(--color-brand);
  background: color-mix(
    in srgb,
    var(--color-brand) 14%,
    color-mix(in srgb, var(--color-surface-1) 86%, transparent)
  );
}
.t-drop-hint__label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  border: 1px solid color-mix(in srgb, var(--color-brand) 45%, transparent);
  border-radius: 999px;
  background: var(--color-surface-2);
  color: var(--color-text-muted);
  font-size: 13.5px;
  font-weight: 600;
}
.t-drop-hint--hover .t-drop-hint__label {
  border-color: var(--color-brand);
  color: var(--color-brand);
}
.t-drop-hint--full {
  border-color: var(--color-border-strong);
}
.t-drop-hint--full .t-drop-hint__label {
  border-color: var(--color-border);
}
@keyframes t-drop-hint-in {
  from {
    opacity: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .t-drop-hint {
    animation: none;
  }
}
</style>
