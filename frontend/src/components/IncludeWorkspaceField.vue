<script setup lang="ts">
import { ToggleField } from '@inator3000/ui-kit/v2'

// The QR / label dialog's and the label page's Include workspace switch
// (lib/codeWorkspace.ts), with what each way does to the scanned link.
const include = defineModel<boolean>({ required: true })
</script>

<template>
  <ToggleField
    v-model="include"
    label="Include workspace"
    on-description="the code opens in this workspace for anyone in it."
    off-description="a smaller code that opens in the scanner’s current workspace."
  />
</template>
