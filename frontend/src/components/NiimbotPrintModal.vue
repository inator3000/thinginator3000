<script setup lang="ts">
import { ref } from 'vue'
import { Button, Modal, ModalFooter } from '@inator/ui-kit/v2'
import type { LabelThing } from '../lib/niimbot/content'
import NiimbotPrintPanel from './NiimbotPrintPanel.vue'

// Print on Niimbot, the quick print of a Thing's QR / label dialog: the
// Labels page's Niimbot print (the same printer connection, settings and
// templates) in a dialog, which stays open while it prints.
defineProps<{
  items: readonly LabelThing[]
  urlOf: (item: LabelThing) => string
}>()
const show = defineModel<boolean>('show', { required: true })
const busy = ref(false)
</script>

<template>
  <Modal
    v-model:show="show"
    title="Print on Niimbot"
    :subtitle="items.length === 1 ? '1 label' : `${items.length} labels`"
    size="compact"
    :busy="busy"
  >
    <NiimbotPrintPanel v-model:busy="busy" :items="items" :url-of="urlOf" @leave="show = false" />
    <template #footer>
      <ModalFooter>
        <Button :disabled="busy" @click="show = false">Close</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>
