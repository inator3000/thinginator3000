<script setup lang="ts">
import { ref } from 'vue'
import { ModalCard, SoftButton } from '@inator/ui-kit'
import type { ThingRef } from '../api/contracts'
import PlacePicker from './PlacePicker.vue'
import ThingPath from './ThingPath.vue'

// The Add form's "Where it lives": the chosen place's path, and the Move
// modal's picker to choose another.
const parentId = defineModel<string | null>({ required: true })
const path = defineModel<ThingRef[]>('path', { required: true })

const picking = ref(false)

function pick(id: string | null, chosen: ThingRef[]) {
  parentId.value = id
  path.value = chosen
  picking.value = false
}
</script>

<template>
  <div class="t-place-field">
    <span class="t-place-field__value">
      <ThingPath v-if="parentId && path.length" :path="path" />
      <span v-else class="t-muted">Not in a place</span>
    </span>
    <span class="t-place-field__action">
      <SoftButton size="small" aria-label="Choose where it lives" @click="picking = true">
        {{ parentId ? 'Change' : 'Choose' }}
      </SoftButton>
    </span>
    <ModalCard v-model:show="picking" title="Where it lives" size="compact" class="t-modal--tall">
      <PlacePicker :open="picking" :current="parentId" @pick="pick" />
    </ModalCard>
  </div>
</template>

<style scoped>
.t-place-field {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 10px;
}
.t-place-field__action {
  flex: none;
}
.t-place-field__value {
  display: flex;
  min-width: 0;
  flex: 1 1 auto;
  color: var(--color-text);
  font-size: 14px;
}
</style>
