<script setup lang="ts">
// What a Thing's contents cost, as a header chip; the breakdown opens on
// hover or keyboard focus, and on a tap where there is no hover.
import { computed, ref } from 'vue'
import { NIcon, NTooltip } from 'naive-ui'
import { CubeOutline } from '@vicons/ionicons5'
import { ToneChip, useMediaQuery } from '@inator/ui-kit'
import type { ContentsValue } from '../api/contracts'
import { moneyText, unpricedText } from '../lib/contentsValue'

const props = defineProps<{ value: ContentsValue; name: string }>()

const hoverable = useMediaQuery('(hover: hover)')
const open = ref(false)
const chip = ref<{ $el?: Element } | null>(null)
const priced = computed(() => props.value.total.length > 0)
const note = computed(() => unpricedText(props.value.unpriced))

function onFocus(event: FocusEvent) {
  if ((event.target as HTMLElement).matches(':focus-visible')) open.value = true
}

// A tap toggles; so do Enter and Space (a click with no pointer behind it),
// which on a hover device is the way back after Escape closed it.
function onClick(event: MouseEvent) {
  if (!hoverable.value || event.detail === 0) open.value = !open.value
}

// The breakdown is teleported, so a tap on the chip itself counts as
// "outside" too: leave that one to onClick.
function onClickOutside(event: MouseEvent) {
  if (chip.value?.$el?.contains(event.target as Node)) return
  open.value = false
}
</script>

<template>
  <n-tooltip
    v-if="priced"
    trigger="manual"
    :show="open"
    placement="bottom-start"
    @clickoutside="onClickOutside"
  >
    <template #trigger>
      <ToneChip
        ref="chip"
        as="button"
        type="button"
        compact
        class="t-value-chip"
        :aria-expanded="open"
        @mouseenter="hoverable && (open = true)"
        @mouseleave="hoverable && (open = false)"
        @focus="onFocus"
        @blur="open = false"
        @click="onClick"
        @keydown.esc="open = false"
      >
        <template #leading
          ><n-icon :size="12"><CubeOutline /></n-icon></template
        >
        <span class="t-num t-value-chip__money">{{ moneyText(value.total) }}</span>
        inside
      </ToneChip>
    </template>
    <dl class="t-value-tip">
      <template v-if="value.parts.length">
        <dt>Parts &amp; slots</dt>
        <dd class="t-num">{{ moneyText(value.parts) }}</dd>
      </template>
      <template v-if="value.inside.length">
        <dt>Inside</dt>
        <dd class="t-num">{{ moneyText(value.inside) }}</dd>
      </template>
      <template v-if="value.own.length">
        <dt>With {{ name }}</dt>
        <dd class="t-num">{{ moneyText(value.with_self) }}</dd>
      </template>
    </dl>
    <p v-if="note" class="t-value-tip__note">{{ note }}</p>
  </n-tooltip>
  <ToneChip v-else compact class="t-value-chip t-value-chip--unpriced">
    <template #leading
      ><n-icon :size="12"><CubeOutline /></n-icon></template
    >
    {{ value.unpriced }}
    inside without price
  </ToneChip>
</template>

<style scoped>
.t-value-chip {
  font: inherit;
  font-size: 12px;
}
button.t-value-chip {
  cursor: pointer;
}
.t-value-chip__money {
  font-weight: 600;
}
.t-value-chip--unpriced {
  color: var(--color-text-muted);
}
.t-value-tip {
  display: grid;
  grid-template-columns: auto auto;
  gap: 4px 14px;
  margin: 0;
  font-size: 13px;
}
.t-value-tip dt {
  opacity: 0.75;
}
.t-value-tip dd {
  margin: 0;
  text-align: right;
}
.t-value-tip__note {
  margin: 6px 0 0;
  font-size: 12px;
  opacity: 0.75;
}
</style>
