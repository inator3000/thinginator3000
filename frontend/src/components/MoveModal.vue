<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Field, Modal, NumberInput } from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { Thing } from '../api/contracts'
import PlacePicker from './PlacePicker.vue'

const props = defineProps<{ thing: Thing }>()
const show = defineModel<boolean>('show', { required: true })
/** The Thing now where it was moved: this one, or the new one some of it went into. */
const emit = defineEmits<{ moved: [thing: Thing] }>()

const moving = ref(false)
const failure = ref('')
// Of a Thing of several, how many go: all of them unless changed. Fewer
// splits it (the server makes a new Thing of that many there), where it is
// now too: "Split N here" leaves a Thing of that many beside the rest.
const total = computed(() => props.thing.quantity ?? 1)
const count = ref<number | null>(total.value)
watch(show, (open) => {
  if (!open) return
  failure.value = ''
  count.value = total.value
})
// What is typed, read as a count it can be: a whole number from 1 to all of them.
const going = computed(() =>
  Math.min(Math.max(Math.round(count.value ?? total.value), 1), total.value),
)
const staying = computed(() => total.value - going.value)

async function moveTo(parentId: string | null) {
  moving.value = true
  failure.value = ''
  try {
    const moved =
      staying.value > 0
        ? await api.moveThing(props.thing.id, parentId, null, going.value)
        : await api.moveThing(props.thing.id, parentId)
    emit('moved', moved)
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The thing could not be moved')
  } finally {
    moving.value = false
  }
}
</script>

<template>
  <!-- `tall`: the list filters as one types and keeps one height. -->
  <Modal v-model:show="show" :title="`Move ${thing.name}`" size="compact" tall :busy="moving">
    <div class="t-move">
      <Field
        v-if="total > 1"
        label="How many"
        :hint="staying > 0 ? `${staying} stay where ${staying === 1 ? 'it is' : 'they are'}` : ''"
        data-testid="move-how-many"
      >
        <NumberInput
          v-model="count"
          :min="1"
          :max="total"
          :precision="0"
          :suffix="`of ${total}`"
          :disabled="moving"
          stepper
          decrease-label="Move one fewer"
          increase-label="Move one more"
        />
      </Field>
      <PlacePicker
        :open="show"
        :current="thing.parent_id"
        :moving="thing.id"
        :busy="moving"
        :failure="failure"
        :split-here="staying > 0 ? going : 0"
        @pick="moveTo"
      />
    </div>
  </Modal>
</template>

<style scoped>
/* How many above the picker, spaced as the picker's own rows. */
.t-move {
  display: grid;
  gap: 12px;
}
</style>
