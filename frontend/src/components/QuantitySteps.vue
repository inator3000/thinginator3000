<script setup lang="ts">
import { Button } from '@inator3000/ui-kit/v2'

// A counted Thing's count with − and + beside it, in a list row: a press is
// the count it should become; − stops at 0 (out of stock). A press never
// opens the row it sits in.
const props = defineProps<{ quantity: number; name: string }>()
const emit = defineEmits<{ step: [next: number] }>()

function press(event: Event, next: number) {
  event.preventDefault()
  event.stopPropagation()
  emit('step', next)
}
</script>

<template>
  <!-- Its presses are its own: no row opens, and no held finger picks the row. -->
  <span
    class="t-steps"
    :class="{ 't-steps--out': quantity === 0 }"
    @click.stop.prevent
    @pointerdown.stop
  >
    <Button
      size="small"
      variant="quiet"
      class="t-steps__step"
      :aria-label="`One fewer ${props.name}`"
      :disabled="quantity <= 0"
      @click="press($event, quantity - 1)"
      >−</Button
    >
    <span class="t-steps__count t-mono" :title="quantity === 0 ? 'Out of stock' : undefined">{{
      quantity
    }}</span>
    <Button
      size="small"
      variant="quiet"
      class="t-steps__step"
      :aria-label="`One more ${props.name}`"
      @click="press($event, quantity + 1)"
      >+</Button
    >
  </span>
</template>

<style scoped>
.t-steps {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  white-space: nowrap;
}
.t-steps__count {
  min-width: 2ch;
  text-align: center;
}
.t-steps--out .t-steps__count {
  color: var(--color-warning);
  font-weight: 600;
}
/* As the Thing page's tile has them. */
.t-steps__step {
  min-width: 28px;
  font-size: 16px;
  font-weight: 600;
}
</style>
