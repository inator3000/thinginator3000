<script setup lang="ts">
import { computed } from 'vue'
import {
  Button,
  Field,
  FormGrid,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  NumberInput,
  SegmentedPicker,
  Select,
} from '@inator3000/ui-kit/v2'
import { NIIMBOT_LABEL_SIZES, pastThePrinthead } from '../lib/niimbot/label'
import { useCodeWorkspace } from '../lib/codeWorkspace'
import { connectedPrinter, niimbot } from '../lib/niimbot/session'
import { CUSTOM_SIZE, MAX_OFFSET, offsetDots, useNiimbotSettings } from '../lib/niimbot/settings'
import { LABEL_ACROSS, LABEL_ALONG } from '../lib/niimbot/templates'
import IncludeWorkspaceField from './IncludeWorkspaceField.vue'

// What rarely changes about the printer, out of the way of printing: the
// labels in it (a size, or a custom one), the density it prints at, the
// offset that moves every print (and the test label's preview) to make up
// for a printer printing off the middle, and Include workspace for the
// codes on them. Kept
// on this device as the print card's other settings are; changes apply at once.
const show = defineModel<boolean>('show', { required: true })
const { settings, size } = useNiimbotSettings()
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
/** What the connected printer leaves blank of the labels chosen, if they are wider than it prints. */
const pastPrinthead = computed(() => pastThePrinthead(size.value, connectedPrinter()))
// Whole dots, as the test label reads: Across + moves the print down, Along + to the right.
const shift = (key: 'across' | 'along') =>
  computed({
    get: () => settings.offset[key],
    set: (value: number | null) => {
      if (value !== null) settings.offset[key] = offsetDots(value)
    },
  })
const offsetAcross = shift('across')
const offsetAlong = shift('along')
const offsetHint = computed(() => {
  const mm = Number((25.4 / niimbot.printer.dpi).toFixed(3))
  return `Dots (1 ≈ ${mm} mm); + moves the print down and right on the test label. Frame cut off at the top? Increase Across.`
})
</script>

<template>
  <Modal v-model:show="show" title="Printer settings" size="narrow" mobile-sheet>
    <FormStack v-if="show">
      <Field label="Labels">
        <Select v-model="sizeId" :options="sizeOptions" aria-label="Labels" />
      </Field>
      <template v-if="settings.sizeId === CUSTOM_SIZE">
        <Field label="Across the tape">
          <NumberInput v-model="across" :min="LABEL_ACROSS[0]" :max="LABEL_ACROSS[1]" suffix="mm" />
        </Field>
        <Field label="Along the tape">
          <NumberInput v-model="along" :min="LABEL_ALONG[0]" :max="LABEL_ALONG[1]" suffix="mm" />
        </Field>
      </template>
      <InlineNotice v-if="pastPrinthead" tone="warning">{{ pastPrinthead }}</InlineNotice>
      <Field label="Density" hint="Darker print at higher numbers; 3 suits most labels.">
        <SegmentedPicker
          v-model="settings.density"
          :options="densityOptions"
          aria-label="Density"
          fit="equal"
        />
      </Field>
      <Field label="Print offset" group :hint="offsetHint">
        <FormGrid :columns="2">
          <Field label="Across">
            <NumberInput
              v-model="offsetAcross"
              :min="-MAX_OFFSET"
              :max="MAX_OFFSET"
              :precision="0"
              suffix="dots"
              aria-label="Across"
            />
          </Field>
          <Field label="Along">
            <NumberInput
              v-model="offsetAlong"
              :min="-MAX_OFFSET"
              :max="MAX_OFFSET"
              :precision="0"
              suffix="dots"
              aria-label="Along"
            />
          </Field>
        </FormGrid>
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
