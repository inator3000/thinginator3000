<script setup lang="ts">
import { computed } from 'vue'
import { Icon, IconGlyph, ToneChip } from '@inator3000/ui-kit/v2'
import type { TagLook } from '../lib/tagLooks'
import { tagColorCss, tagLook } from '../lib/tagLooks'

// A tag as a chip: its icon before its name and the chip in its colour, when
// it has them; else the tag glyph on the chip's own grey, as tags always were.
// `look` draws it as given (the Tags settings page, before it is saved);
// without it, as the workspace's tag of that name is.
const props = defineProps<{ name: string; look?: TagLook | null }>()

const shown = computed(() => (props.look === undefined ? tagLook(props.name) : props.look))
</script>

<template>
  <ToneChip compact :color="tagColorCss(shown?.color)">
    <template #leading>
      <IconGlyph v-if="shown?.icon" :value="shown.icon" fallback="tag" :size="12" />
      <Icon v-else name="tag" :size="12" />
    </template>
    <slot>{{ name }}</slot>
  </ToneChip>
</template>
