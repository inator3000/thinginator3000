<script setup lang="ts">
import { computed } from 'vue'
import { Button, Card, CardAction, CardContent, CardHeader, icons } from '@inator3000/ui-kit/v2'
import type { Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'
import { detailSpecs, firstFocus, shownSpecs } from '../lib/thingSpecs'
import { useCanEdit, useEditMode } from '../lib/editMode'
import LinkValue from './LinkValue.vue'
import SpecValue from './SpecValue.vue'

// The Details card: tiles, one per field. In edit mode every field, the empty
// ones as a dashed "tap to set"; in view mode only the filled ones, and no
// card without any.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{
  edit: [focus: ThingFormFocus]
  /** The quantity's − or + pressed: the count it should become. */
  quantity: [next: number]
}>()

const edit = useEditMode()
const canEdit = useCanEdit()
// In edit mode the quantity steps by one from its tile, down to 0: the
// form is a long way round for "I bought another". A counted Thing's
// (a consumable's) steps in view mode too: taking one is what it is for.
const stepped = (spec: { focus: string }) =>
  spec.focus === 'quantity' && (edit.value || (canEdit && props.thing.counted))
const specs = computed(() => detailSpecs(props.thing))
const shown = computed(() => shownSpecs(specs.value, edit.value))
</script>

<template>
  <Card v-if="edit || shown.length">
    <CardHeader title="Details">
      <template v-if="edit" #actions>
        <CardAction label="Edit details" @click="emit('edit', firstFocus(specs))">
          <icons.edit />
        </CardAction>
      </template>
    </CardHeader>
    <CardContent>
      <div v-if="shown.length" class="t-specs">
        <template v-for="spec in shown" :key="spec.focus">
          <div v-if="spec.value" class="t-spec" :class="{ 't-qty': stepped(spec) }">
            <span class="t-spec__label">{{ spec.label }}</span>
            <SpecValue :text="spec.value"
              ><LinkValue v-if="spec.link" :url="spec.value" />
              <template v-else>{{ spec.value }}</template></SpecValue
            >
            <span v-if="stepped(spec)" class="t-qty__steps">
              <Button
                size="small"
                variant="quiet"
                class="t-qty__step"
                aria-label="One fewer"
                :disabled="thing.quantity <= 0"
                @click="emit('quantity', thing.quantity - 1)"
                >−</Button
              >
              <Button
                size="small"
                variant="quiet"
                class="t-qty__step"
                aria-label="One more"
                @click="emit('quantity', thing.quantity + 1)"
                >+</Button
              >
            </span>
          </div>
          <button
            v-else
            type="button"
            class="t-spec t-spec--empty"
            :class="{ 't-spec--required': spec.required }"
            :aria-label="`${spec.label}: ${spec.required ? 'required, ' : ''}tap to set`"
            @click="emit('edit', spec.focus)"
          >
            <span class="t-spec__label">{{ spec.label }}</span>
            <span class="t-spec__value t-spec__value--empty"
              ><span v-if="spec.required" class="t-set__required">required</span>
              tap to set</span
            >
          </button>
        </template>
      </div>
    </CardContent>
  </Card>
</template>

<style scoped>
/* The quantity's tile with its − and + at its end, level with its value. */
.t-qty {
  position: relative;
}
.t-qty__steps {
  position: absolute;
  right: 6px;
  bottom: 6px;
  display: flex;
  gap: 2px;
}
.t-qty__step {
  min-width: 28px;
  font-size: 16px;
  font-weight: 600;
}
</style>
