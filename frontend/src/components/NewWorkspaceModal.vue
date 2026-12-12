<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  Field,
  FormStack,
  Modal,
  ModalFooter,
  TextInput,
  requestFailureMessage,
  useToast,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import { useAuthStore } from '../stores/auth'
import { switchWorkspace } from '../lib/workspaces'

// Settings → Workspaces' "New workspace": a name, then the app starts over in it.
const show = defineModel<boolean>('show', { required: true })
const auth = useAuthStore()
const router = useRouter()
const toast = useToast()

const name = ref('')
const busy = ref(false)
const failure = ref('')
watch(show, (open) => {
  if (!open) return
  name.value = ''
  failure.value = ''
})
const dirty = computed(() => !!name.value.trim())

async function create() {
  const wanted = name.value.trim()
  if (!wanted || busy.value) return
  busy.value = true
  failure.value = ''
  try {
    const workspace = await api.createWorkspace(wanted)
    // The new membership has to be known before it can be the active one.
    await auth.refreshMe()
    name.value = ''
    show.value = false
    if (await switchWorkspace(router, auth.setActiveWorkspace, workspace.id)) {
      toast.success(`${workspace.name} created`)
    }
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The workspace could not be created')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal v-model:show="show" title="New workspace" size="compact" :busy="busy" :dirty="dirty">
    <form @submit.prevent="create">
      <FormStack>
        <Field
          label="Name"
          hint="You can rename it later. Things, places and classes start empty."
          :error="failure"
        >
          <TextInput v-model="name" :maxlength="80" aria-label="Name" autocomplete="off" />
        </Field>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :disabled="!name.trim()" :loading="busy" @click="create">
          Create and switch
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>
