<script setup lang="ts">
import { ref, useId } from 'vue'
import { SettingsRow, Toggle } from '@inator/ui-kit/v2'
import { scannerSoundOn, setScannerSound } from '../../lib/scannerSound'

// Settings → Account → Preferences: Scanner sound, whether Scan beeps as it
// reads a code (lib/scannerSound.ts). On this device; on at first.
const id = useId()
const on = ref(scannerSoundOn())
function change(next: boolean) {
  on.value = next
  setScannerSound(next)
}
</script>

<template>
  <SettingsRow
    label="Scanner sound"
    description="A short beep as Scan reads a code. On this device."
    :control-id="id"
  >
    <Toggle :id="id" :model-value="on" @update:model-value="change" />
  </SettingsRow>
</template>
