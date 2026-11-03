<script setup lang="ts">
import FormBlock from './FormBlock.vue'

// A block of the Thing form a card's pencil can open it at, lit while it is the one asked for.
defineProps<{
  /** The section a pencil names (`data-section`). */
  name: string
  lit: boolean
  title: string
  removed: boolean
  cleared?: string
  fixed?: boolean
}>()
const emit = defineEmits<{ remove: []; undo: [] }>()
</script>

<template>
  <FormBlock
    :title="title"
    :removed="removed"
    :cleared="cleared"
    :fixed="fixed"
    :data-section="name"
    class="t-form__section"
    :class="{ 't-form__section--lit': lit }"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <template v-if="$slots.actions" #actions>
      <slot name="actions" />
    </template>
    <slot />
  </FormBlock>
</template>

<style scoped>
/* The section a card's pencil opened the form at, outlined for a moment; it
   scrolls in with room for the outline above its heading. */
.t-form__section {
  scroll-margin-top: 12px;
  border-radius: 12px;
  outline: 2px solid transparent;
  outline-offset: 3px;
  transition: outline-color 0.6s ease;
}
.t-form__section--lit {
  outline-color: color-mix(in srgb, var(--color-brand) 45%, transparent);
  transition: none;
}
</style>
