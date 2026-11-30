<script setup lang="ts">
import { ref } from 'vue'
import { Button, Icon } from '@inator/ui-kit/v2'
import { scannerSoundOn, setScannerSound } from '../../../lib/scannerSound'

// Scan's sound switch: a speaker in the camera's top-left corner (or in the
// Camera card's header when there is no camera, as a number typed beeps
// too). Pressed while the sound is off; the tooltip says what a click does.
// The choice is kept on this device (lib/scannerSound.ts), read when the
// switch is drawn.
defineProps<{ overCamera?: boolean }>()

const on = ref(scannerSoundOn())
function toggle() {
  on.value = !on.value
  setScannerSound(on.value)
}
</script>

<template>
  <Button
    :class="['t-sound', { 't-sound--camera': overCamera }]"
    :variant="overCamera ? 'ghost' : 'quiet'"
    shape="round"
    size="medium"
    icon-only
    aria-label="Mute scanner sound"
    :aria-pressed="on ? 'false' : 'true'"
    :title="on ? 'Mute scanner sound' : 'Unmute scanner sound'"
    @click="toggle"
  >
    <template #icon><Icon :name="on ? 'sound' : 'muted'" /></template>
  </Button>
</template>

<style scoped>
/* Over the picture: white on a dark disc, whatever the camera shows. */
.t-sound.t-sound--camera {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 1;
  color: #fff;
  background: rgb(0 0 0 / 0.45);
}
.t-sound.t-sound--camera:hover {
  background: rgb(0 0 0 / 0.6);
}
</style>
