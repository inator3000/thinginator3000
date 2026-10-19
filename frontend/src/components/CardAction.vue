<script setup lang="ts">
import type { Component } from 'vue'
import { NIcon, NTooltip } from 'naive-ui'
import type { RouteLocationRaw } from 'vue-router'
import { SoftButton, useMediaQuery } from '@inator/ui-kit'

// A card header's action as one small icon: the label is its name for screen
// readers and its tooltip with a mouse. Every card header uses this, so the
// icons share one size and line up with the title the same way. The page
// header passes `page` to match the size of the ⋮ menu button beside it.
const props = defineProps<{
  label: string
  icon: Component
  disabled?: boolean
  to?: RouteLocationRaw
  page?: boolean
}>()
const emit = defineEmits<{ click: [event: MouseEvent] }>()

// A tap on a touch screen would leave the tooltip standing over the drawer it opened.
const hover = useMediaQuery('(hover: hover)')
</script>

<template>
  <n-tooltip :disabled="!hover" :delay="350" placement="top">
    <template #trigger>
      <SoftButton
        :size="props.page ? 'small' : 'tiny'"
        :variant="props.page ? 'soft' : 'quiet'"
        icon-only
        :aria-label="label"
        :disabled="disabled"
        :to="to"
        @click="(event: MouseEvent) => emit('click', event)"
      >
        <template #icon
          ><n-icon :size="props.page ? undefined : 17"><component :is="icon" /></n-icon></template
        >
      </SoftButton>
    </template>
    {{ label }}
  </n-tooltip>
</template>
