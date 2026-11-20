<script setup lang="ts">
import { useToast } from '@inator/ui-kit/v2'

// The asset label as a chip in the Thing header; a tap copies it and says so
// through the kit's v2 toasts, so the page has one toast column (the kit's
// v1 CopyButton still speaks through the v1 message provider).
const props = defineProps<{ label: string }>()
const toast = useToast()

async function copy() {
  try {
    await navigator.clipboard.writeText(props.label)
    toast.success('Asset ID copied')
  } catch {
    toast.error('Copy failed')
  }
}
</script>

<template>
  <button
    type="button"
    class="t-asset"
    :aria-label="`Copy Asset ID: ${label}`"
    :title="`Copy Asset ID: ${label}`"
    @click="copy"
  >
    {{ label }}
  </button>
</template>

<style scoped>
.t-asset {
  appearance: none;
  height: 22px;
  padding: 0 8px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: transparent;
  color: var(--color-text);
  font: inherit;
  font-family: var(--ik-font-mono);
  font-size: 12px;
  line-height: 20px;
  cursor: pointer;
}
/* A 22px chip in a row of chips: its press area reaches 32px tall, as the
   list chip's beside it does, without spacing the row out. */
.t-asset {
  position: relative;
}
.t-asset::after {
  content: '';
  position: absolute;
  inset: -5px 0;
}
.t-asset:hover {
  background: var(--color-surface-2);
}
.t-asset:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
</style>
