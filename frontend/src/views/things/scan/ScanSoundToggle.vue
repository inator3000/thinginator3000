<script setup lang="ts">
import { ref } from 'vue'
import { Button, Icon } from '@inator3000/ui-kit/v2'
import { scannerSoundOn, setScannerSound } from '../../../lib/scannerSound'

// Scan several's sound switch: a speaker among the page header's actions,
// top right (an icon button like Things' Scan), only in Scan several, the
// one mode that beeps, with or without a camera as a number typed beeps
// too. Pressed while the sound is off; the tooltip says what a click does.
// The choice is kept on this device (lib/scannerSound.ts), read when the
// switch is drawn.
const on = ref(scannerSoundOn())
function toggle() {
  on.value = !on.value
  setScannerSound(on.value)
}
</script>

<template>
  <Button
    icon-only
    aria-label="Mute scanner sound"
    :aria-pressed="on ? 'false' : 'true'"
    :title="on ? 'Mute scanner sound' : 'Unmute scanner sound'"
    @click="toggle"
  >
    <template #icon><Icon :name="on ? 'sound' : 'muted'" /></template>
  </Button>
</template>
