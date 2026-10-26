<script setup lang="ts">
import { computed } from 'vue'
import { CreateOutline } from '@vicons/ionicons5'
import { CardAction, PageCard, SectionHeader } from '@inator/ui-kit'
import type { Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'
import { detailSpecs, firstFocus, offeredSpecs } from '../lib/thingSpecs'

// The Details card: the filled fields, then the empty ones offered for a tap.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()

const specs = computed(() => detailSpecs(props.thing))
const filledSpecs = computed(() => specs.value.filter((spec) => spec.value))
const emptySpecs = computed(() => offeredSpecs(specs.value))
</script>

<template>
  <PageCard>
    <SectionHeader title="Details" size="sm">
      <template #actions>
        <CardAction
          label="Edit details"
          :icon="CreateOutline"
          @click="emit('edit', firstFocus(specs))"
        />
      </template>
    </SectionHeader>
    <div class="inator-page-card__body t-specs">
      <div v-for="spec in filledSpecs" :key="spec.focus" class="t-spec">
        <span class="t-spec__label">{{ spec.label }}</span>
        <span class="t-spec__value">{{ spec.value }}</span>
      </div>
      <button
        v-for="spec in emptySpecs"
        :key="spec.focus"
        type="button"
        class="t-spec t-spec--empty"
        @click="emit('edit', spec.focus)"
      >
        <span class="t-spec__label">{{ spec.label }}</span>
        <span class="t-spec__value t-spec__value--empty">tap to set</span>
      </button>
    </div>
  </PageCard>
</template>
