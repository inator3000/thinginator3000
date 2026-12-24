<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  NumberInput,
  SegmentedPicker,
  TextArea,
} from '@inator3000/ui-kit/v2'
import ThingLabel from './ThingLabel.vue'
import {
  CUSTOM_COPIES_MAX,
  CUSTOM_TEXT_MAX,
  type CustomAlign,
  type CustomLabel,
  customText,
} from '../lib/customLabels'
import type { LabelFormat } from '../lib/labels'
import { fitOnSheet, renderCustom } from '../lib/niimbot/customText'
import { type Bitmap, bitmapPixels } from '../lib/niimbot/label'
import { useLabelFonts } from '../lib/niimbot/labelFonts'
import { drawingPrinter } from '../lib/niimbot/session'
import { useNiimbotSettings } from '../lib/niimbot/settings'
import { mm } from '../lib/niimbot/templates'

// The Labels page's Add custom, and Edit on such a row: a text of one's own,
// how many copies and how its lines are aligned, drawn as it will print at
// the size chosen under Print on (the Niimbot's dots, or a sheet's label).
// Enter adds a text of one line; Shift+Enter starts another, and with several
// lines Enter does too and Ctrl+Enter (⌘+Enter) adds. A finger's
// keyboard has no Shift+Enter, so there Enter always starts a line.
const props = defineProps<{
  /** The label edited; null for a new one. */
  label: CustomLabel | null
  /** The copies that still fit in To print. */
  room: number
  /** The sheet's or roll's label it prints on; null: the Niimbot's. */
  format: LabelFormat | null
}>()
const emit = defineEmits<{ close: []; save: [label: CustomLabel] }>()

const typed = ref(props.label?.text ?? '')
const align = ref<CustomAlign>(props.label?.align ?? 'center')
const copies = ref<number | null>(props.label?.copies ?? 1)
const ALIGNS = [
  { value: 'left', label: 'Left' },
  { value: 'center', label: 'Center' },
  { value: 'right', label: 'Right' },
]

const text = computed(() => customText(typed.value))
const most = computed(() => Math.min(CUSTOM_COPIES_MAX, props.room))
const copiesError = computed(() =>
  (copies.value ?? 0) > most.value
    ? most.value < CUSTOM_COPIES_MAX
      ? `At most ${most.value}: the list is nearly full.`
      : `At most ${most.value}.`
    : '',
)
const ready = computed(() => !!text.value && (copies.value ?? 0) >= 1 && !copiesError.value)
const drawn = computed<CustomLabel>(() => ({ text: text.value, align: align.value, copies: 1 }))

function save() {
  if (ready.value) emit('save', { ...drawn.value, copies: copies.value! })
}
const byFinger = window.matchMedia?.('(hover: none) and (pointer: coarse)').matches ?? false
/** What the keyboard's Enter does not do now. */
const hint = computed(() => {
  if (byFinger) return undefined
  return typed.value.includes('\n') ? 'Ctrl+Enter adds it.' : 'Shift+Enter starts a new line.'
})
function onEnter(event: KeyboardEvent) {
  // An input method's Enter picks its word.
  if (event.isComposing) return
  const always = event.ctrlKey || event.metaKey
  if (!always && (event.shiftKey || byFinger || typed.value.includes('\n'))) return
  event.preventDefault()
  save()
}

// The preview, at the size chosen under Print on.
const fonts = useLabelFonts()
const { size } = useNiimbotSettings()
const words = computed(() =>
  props.format
    ? `${mm(props.format.width)} × ${mm(props.format.height)} mm`
    : `${mm(size.value.across)} × ${mm(size.value.along)} mm`,
)
const dots = computed(() => {
  // Drawn again once the labels' fonts are there.
  void fonts.value
  return props.format ? null : renderCustom(drawn.value, size.value, drawingPrinter())
})
const cut = computed(() => {
  if (!text.value) return false
  return props.format ? fitOnSheet(drawn.value, props.format, fonts.value).cut : !!dots.value?.cut
})
const canvas = useTemplateRef<HTMLCanvasElement>('canvas')
watch([canvas, dots], ([element, now]) => element && now && paint(element, now.bitmap), {
  flush: 'post',
})
function paint(element: HTMLCanvasElement, bitmap: Bitmap) {
  element.width = bitmap.width
  element.height = bitmap.height
  element
    .getContext('2d')
    ?.putImageData(new ImageData(bitmapPixels(bitmap), bitmap.width, bitmap.height), 0, 0)
}
/** The preview's height at most, in CSS pixels. */
const TALL = 160
const box = useTemplateRef<HTMLDivElement>('box')
const room = ref(0)
const observer = new ResizeObserver(([entry]) => {
  room.value = entry?.contentRect.width ?? 0
})
watch(box, (element, old) => {
  if (old) observer.unobserve(old)
  if (element) observer.observe(element)
})
onBeforeUnmount(() => observer.disconnect())
const fit = computed(() => {
  if (!props.format || !room.value) return 1
  const px = 96 / 25.4
  return Math.min(room.value / (props.format.width * px), TALL / (props.format.height * px))
})
</script>

<template>
  <Modal
    show
    :title="label ? 'Edit custom label' : 'Add custom label'"
    size="narrow"
    data-testid="labels-custom"
    @update:show="(open: boolean) => open || emit('close')"
  >
    <FormStack>
      <Field label="Text" :hint="hint">
        <TextArea
          v-model="typed"
          :min-rows="2"
          :max-rows="6"
          :maxlength="CUSTOM_TEXT_MAX"
          @keydown.enter="onEnter"
        />
      </Field>
      <div class="t-custom__pair">
        <Field label="Copies" :error="copiesError">
          <NumberInput
            v-model="copies"
            :min="1"
            :max="most"
            :precision="0"
            :clamp="false"
            stepper
          />
        </Field>
        <Field label="Align">
          <SegmentedPicker v-model="align" :options="ALIGNS" aria-label="Align" fit="equal" />
        </Field>
      </div>
      <figure class="t-custom__preview" aria-label="Preview">
        <div ref="box" class="t-custom__box">
          <div v-if="format" class="t-custom__sheet" :style="{ zoom: fit }">
            <ThingLabel
              :slots="[null]"
              :custom="drawn"
              :template="{ size: { along: format.width, across: format.height }, items: [] }"
              :format="format"
            />
          </div>
          <canvas
            v-else
            ref="canvas"
            class="t-custom__dots"
            role="img"
            :aria-label="`Label of ${text}`"
          />
        </div>
        <figcaption>{{ words }}</figcaption>
      </figure>
      <InlineNotice v-if="cut" tone="warning" data-testid="labels-custom-cut">
        Too long for this label: the end is cut off. Shorten it, or choose a larger label under
        Print on.
      </InlineNotice>
    </FormStack>
    <template #footer>
      <ModalFooter>
        <Button @click="emit('close')">Cancel</Button>
        <Button variant="primary" :disabled="!ready" @click="save">{{
          label ? 'Save' : 'Add'
        }}</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-custom__pair {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
  gap: 12px;
}
.t-custom__preview {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 12px;
  border-radius: 10px;
  background: var(--color-surface-inset);
}
.t-custom__box {
  display: grid;
  justify-items: center;
  min-width: 0;
}
.t-custom__sheet,
.t-custom__dots {
  border-radius: 6px;
  background: #fff;
  box-shadow:
    0 0 0 1px rgb(0 0 0 / 0.1),
    0 1px 4px rgb(0 0 0 / 0.12);
}
.t-custom__sheet {
  overflow: hidden;
}
.t-custom__dots {
  max-width: 100%;
  max-height: 160px;
}
.t-custom__preview figcaption {
  color: var(--color-text-muted);
  font-size: 12px;
  text-align: center;
}
</style>
