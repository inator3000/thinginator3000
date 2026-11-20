<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  Button,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  Radio,
  RadioGroup,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { ChildrenPolicy, Thing } from '../api/contracts'

const props = defineProps<{ thing: Thing }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ deleted: [] }>()

const policy = ref<ChildrenPolicy>('move_to_parent')
const busy = ref(false)
const failure = ref('')

watch(show, (open) => {
  if (!open) return
  policy.value = 'move_to_parent'
  failure.value = ''
})

async function remove() {
  busy.value = true
  failure.value = ''
  try {
    const { id, children_count, descendants_count } = props.thing
    if (children_count && policy.value === 'delete_subtree')
      // As many as the dialog says go with it, or the server refuses (409).
      await api.deleteThing(id, 'delete_subtree', descendants_count)
    else await api.deleteThing(id, children_count ? policy.value : undefined)
    show.value = false
    emit('deleted')
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The thing could not be deleted')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal v-model:show="show" :title="`Delete ${thing.name}?`" size="narrow" :busy="busy">
    <FormStack>
      <p class="t-delete__text">
        It disappears from your things. To keep it in its history instead, mark it as gone.
      </p>
      <template v-if="thing.children_count">
        <p class="t-delete__text">
          It holds {{ thing.descendants_count }}
          {{ thing.descendants_count === 1 ? 'thing' : 'things' }}. What happens to them?
        </p>
        <RadioGroup v-model="policy" aria-label="What happens to the things it holds">
          <Radio value="move_to_parent">
            Move them to
            {{ thing.path.length ? thing.path[thing.path.length - 1].name : 'the top level' }}
          </Radio>
          <Radio value="delete_subtree">Delete them too</Radio>
        </RadioGroup>
      </template>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" tone="danger" :loading="busy" @click="remove">Delete</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-delete__text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
</style>
