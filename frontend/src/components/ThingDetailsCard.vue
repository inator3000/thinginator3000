<script setup lang="ts">
import { computed } from 'vue'
import { CreateOutline } from '@vicons/ionicons5'
import { Card, CardAction, CardContent, CardHeader } from '@inator/ui-kit/v2'
import type { Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'
import { detailSpecs, firstFocus, shownSpecs } from '../lib/thingSpecs'
import { useEditMode } from '../lib/editMode'
import LinkValue from './LinkValue.vue'

// The Details card: tiles, one per field. In edit mode every field, the empty
// ones as a dashed "tap to set"; in view mode only the filled ones, and no
// card without any.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()

const edit = useEditMode()
const specs = computed(() => detailSpecs(props.thing))
const shown = computed(() => shownSpecs(specs.value, edit.value))
</script>

<template>
  <Card v-if="edit || shown.length">
    <CardHeader title="Details">
      <template v-if="edit" #actions>
        <CardAction label="Edit details" @click="emit('edit', firstFocus(specs))">
          <CreateOutline />
        </CardAction>
      </template>
    </CardHeader>
    <CardContent>
      <div v-if="shown.length" class="t-specs">
        <template v-for="spec in shown" :key="spec.focus">
          <div v-if="spec.value" class="t-spec">
            <span class="t-spec__label">{{ spec.label }}</span>
            <span class="t-spec__value"
              ><LinkValue v-if="spec.link" :url="spec.value" />
              <template v-else>{{ spec.value }}</template></span
            >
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
