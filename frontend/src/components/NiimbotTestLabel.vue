<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef, watchEffect } from 'vue'
import { Button, Modal, ModalFooter, Progress, useToast } from '@inator3000/ui-kit/v2'
import { renderCalibration } from '../lib/niimbot/calibration'
import { bitmapPixels, loadLabelFonts, offsetLabel } from '../lib/niimbot/label'
import {
  connectNiimbot,
  drawingPrinter,
  niimbot,
  niimbotErrorMessage,
  type PrintProgress,
  printOnNiimbot,
} from '../lib/niimbot/session'
import { useNiimbotSettings } from '../lib/niimbot/settings'

// The test label in a dialog: the calibration label (lib/niimbot/calibration)
// for the size and density chosen and the printer connected (none: the
// whole label, as it would print on a printer as wide), shown at its size and
// larger, with what to look for on the print; Print test label
// connects first if need be and prints one. The preview is moved by the
// printer's offset as the print is (Printer settings), so it shows what lands.
const show = defineModel<boolean>('show', { required: true })
const toast = useToast()
const { settings, size } = useNiimbotSettings()

const fontsReady = ref(false)
void loadLabelFonts().then(() => {
  fontsReady.value = true
})
const bitmap = computed(() => {
  // Drawn again once the fonts are in, as the labels are.
  void fontsReady.value
  const label = renderCalibration({ size: size.value, density: settings.density }, drawingPrinter())
  return offsetLabel(label, settings.offset)
})
const description = computed(
  () =>
    `${size.value.along} × ${size.value.across} mm · ${drawingPrinter().dpi} dpi · density ${settings.density}`,
)

// Both canvases painted with the label's dots, one canvas pixel a dot.
const large = useTemplateRef<HTMLCanvasElement>('large')
const actual = useTemplateRef<HTMLCanvasElement>('actual')
watchEffect(
  () => {
    const dots = bitmap.value
    for (const canvas of [large.value, actual.value]) {
      if (!canvas) continue
      canvas.width = dots.width
      canvas.height = dots.height
      canvas
        .getContext('2d')
        ?.putImageData(new ImageData(bitmapPixels(dots), dots.width, dots.height), 0, 0)
    }
  },
  { flush: 'post' },
)

const progress = ref<PrintProgress | null>(null)
let abort: AbortController | null = null
async function print() {
  if (progress.value) return
  if (niimbot.connection !== 'connected') {
    try {
      await connectNiimbot()
    } catch (error) {
      const message = niimbotErrorMessage(error)
      if (message) toast.error(message)
      return
    }
  }
  const controller = new AbortController()
  abort = controller
  progress.value = { phase: 'sending', done: 0, total: 1 }
  try {
    // For the printer now connected: its dots may differ from the preview's.
    const label = renderCalibration(
      { size: size.value, density: settings.density },
      niimbot.printer,
    )
    const result = await printOnNiimbot(
      { labels: [label], copies: 1, density: settings.density, offset: { ...settings.offset } },
      { signal: controller.signal, onProgress: (next) => (progress.value = next) },
    )
    if (result === 'cancelled') toast.info('Printing canceled.')
    else toast.success('Printed the test label.')
  } catch (error) {
    const message = niimbotErrorMessage(error)
    if (message) toast.error(message)
  } finally {
    progress.value = null
    abort = null
  }
}
onBeforeUnmount(() => abort?.abort())
</script>

<template>
  <Modal
    v-model:show="show"
    title="Test label"
    :subtitle="description"
    size="medium"
    :busy="!!progress"
    mobile-sheet
  >
    <div v-if="show" class="t-test">
      <figure class="t-test__stage">
        <canvas
          ref="large"
          class="t-test__label t-test__label--large"
          role="img"
          aria-label="The test label"
          data-testid="test-label"
        />
        <figcaption>Enlarged, one square a printer dot</figcaption>
      </figure>
      <figure class="t-test__stage t-test__stage--actual">
        <canvas
          ref="actual"
          class="t-test__label"
          :style="{ width: `${size.along}mm` }"
          aria-hidden="true"
        />
        <figcaption>About its real size</figcaption>
      </figure>
      <ul class="t-test__checks">
        <li>
          <strong>Frame</strong>
          all round: the print starts and ends on the label. A side cut off, or one corner square
          nearer its edge than the other: move the print with Print offset in Printer settings until
          all four sit even.
        </li>
        <li>
          <strong>Corner squares</strong>
          the same distance from every edge: the label sits square under the printhead.
        </li>
        <li><strong>Ruler</strong>: a tick a millimeter, every fifth longer, for its length.</li>
        <li>
          <strong>Lines</strong>
          1 to 4 dots, down and across: the thinnest one that stays whole.
        </li>
        <li>
          <strong>Checker</strong>: even gray at the right density, blotted when too dark, white
          streaks when too light (or a printhead dot that no longer prints).
        </li>
        <li
          ><strong>Text</strong>
          from 4 pt up, each sample naming its size: the smallest that still reads.</li
        >
      </ul>
      <Progress
        v-if="progress"
        :value="progress.done"
        :max="progress.total"
        active
        label="Printing the test label"
        data-testid="niimbot-progress"
      />
    </div>
    <template #footer>
      <ModalFooter>
        <Button :disabled="!!progress" @click="show = false">Close</Button>
        <Button variant="primary" :loading="!!progress" @click="print">Print test label</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-test {
  display: grid;
  gap: 14px;
  min-width: 0;
}
.t-test__stage {
  display: grid;
  justify-items: center;
  gap: 6px;
  margin: 0;
  padding: 12px;
  border-radius: 10px;
  background: var(--color-surface-inset);
}
.t-test__stage figcaption {
  color: var(--color-text-muted);
  font-size: 12px;
}
.t-test__label {
  max-width: 100%;
  height: auto;
  background: #fff;
  box-shadow:
    0 0 0 1px rgb(0 0 0 / 0.1),
    0 1px 4px rgb(0 0 0 / 0.12);
  image-rendering: pixelated;
}
.t-test__label--large {
  width: 100%;
}
.t-test__checks {
  display: grid;
  gap: 4px;
  margin: 0;
  padding-left: 18px;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-test__checks strong {
  color: var(--color-text-strong);
  font-weight: 600;
}
</style>
