<script setup lang="ts">
import { computed } from 'vue'
import {
  Button,
  Field,
  FormStack,
  Modal,
  ModalFooter,
  NumberInput,
  SegmentedPicker,
  Select,
} from '@inator/ui-kit/v2'
import { NIIMBOT_LABEL_SIZES } from '../lib/niimbot/label'
import { useCodeWorkspace } from '../lib/codeWorkspace'
import { CUSTOM_SIZE, useNiimbotSettings } from '../lib/niimbot/settings'
import IncludeWorkspaceField from './IncludeWorkspaceField.vue'

// What rarely changes about the printer, out of the way of printing: the
// labels in it (a size, or a custom one), the density it prints at, and
// Include workspace for the codes on them. Kept
// on this device as the print card's other settings are; changes apply at once.
const show = defineModel<boolean>('show', { required: true })
const { settings } = useNiimbotSettings()
// The same switch as on Sheets & PDF: off, a smaller code with coarser squares.
const { include } = useCodeWorkspace()

const sizeOptions = [
  ...NIIMBOT_LABEL_SIZES.map((one) => ({ value: one.id, label: one.name })),
  { value: CUSTOM_SIZE, label: 'Custom size' },
]
const densityOptions = [1, 2, 3, 4, 5].map((value) => ({ value, label: String(value) }))
const sizeId = computed({
  get: () => settings.sizeId,
  set: (value: string | null) => {
    if (value) settings.sizeId = value
  },
})
const number = (key: 'customAcross' | 'customAlong') =>
  computed({
    get: () => settings[key],
    set: (value: number | null) => {
      if (value !== null) settings[key] = value
    },
  })
const across = number('customAcross')
const along = number('customAlong')
</script>

<template>
  <Modal v-model:show="show" title="Printer settings" size="narrow" mobile-sheet>
    <FormStack v-if="show">
      <Field label="Labels">
        <Select v-model="sizeId" :options="sizeOptions" aria-label="Labels" />
      </Field>
      <template v-if="settings.sizeId === CUSTOM_SIZE">
        <Field label="Across the tape">
          <NumberInput v-model="across" :min="5" :max="50" suffix="mm" />
        </Field>
        <Field label="Along the tape">
          <NumberInput v-model="along" :min="10" :max="200" suffix="mm" />
        </Field>
      </template>
      <Field label="Density" hint="Darker print at higher numbers; 3 suits most labels.">
        <SegmentedPicker
          v-model="settings.density"
          :options="densityOptions"
          aria-label="Density"
          fit="equal"
        />
      </Field>
      <IncludeWorkspaceField v-model="include" />
    </FormStack>
    <template #footer>
      <ModalFooter>
        <Button variant="primary" @click="show = false">Done</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>
