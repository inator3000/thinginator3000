<script setup lang="ts">
import { computed } from 'vue'
import { CreateOutline } from '@vicons/ionicons5'
import { CardAction, PageCard, SectionHeader } from '@inator/ui-kit'
import type { Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'
import { detailSpecs, firstFocus, foldEmpty } from '../lib/thingSpecs'
import EmptyFieldsFold from './EmptyFieldsFold.vue'

// The Details card: the filled fields, the required empty ones, the rest folded.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()

const specs = computed(() => detailSpecs(props.thing))
const fold = computed(() => foldEmpty(specs.value))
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
    <div class="inator-page-card__body">
      <div v-if="fold.shown.length" class="t-specs">
        <template v-for="spec in fold.shown" :key="spec.focus">
          <div v-if="spec.value" class="t-spec">
            <span class="t-spec__label">{{ spec.label }}</span>
            <span class="t-spec__value">{{ spec.value }}</span>
          </div>
          <button
            v-else
            type="button"
            class="t-spec t-spec--empty t-spec--required"
            @click="emit('edit', spec.focus)"
          >
            <span class="t-spec__label">{{ spec.label }}</span>
            <span class="t-spec__value t-spec__value--empty">tap to set</span>
          </button>
        </template>
      </div>
      <EmptyFieldsFold :key="thing.id" :count="fold.folded.length">
        <div class="t-specs">
          <button
            v-for="spec in fold.folded"
            :key="spec.focus"
            type="button"
            class="t-spec t-spec--empty"
            @click="emit('edit', spec.focus)"
          >
            <span class="t-spec__label">{{ spec.label }}</span>
            <span class="t-spec__value t-spec__value--empty">tap to set</span>
          </button>
        </div>
      </EmptyFieldsFold>
    </div>
  </PageCard>
</template>
