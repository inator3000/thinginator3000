<script setup lang="ts">
import { ref, watch } from 'vue'
import { Modal } from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { Thing } from '../api/contracts'
import PlacePicker from './PlacePicker.vue'

const props = defineProps<{ thing: Thing }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ moved: [thing: Thing] }>()

const moving = ref(false)
const failure = ref('')
watch(show, (open) => {
  if (open) failure.value = ''
})

async function moveTo(parentId: string | null) {
  moving.value = true
  failure.value = ''
  try {
    const moved = await api.moveThing(props.thing.id, parentId)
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
    <PlacePicker
      :open="show"
      :current="thing.parent_id"
      :moving="thing.id"
      :busy="moving"
      :failure="failure"
      @pick="moveTo"
    />
  </Modal>
</template>
