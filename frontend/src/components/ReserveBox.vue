<script setup lang="ts">
import { type ComponentPublicInstance, computed, ref, useTemplateRef, watch } from 'vue'
import { Button, Field, InlineNotice, NumberInput, TextInput } from '@inator3000/ui-kit/v2'
import type { PublicThing } from '../api/contracts'
import { formatCode } from '../lib/reservations'
import RecoveryCode from './RecoveryCode.vue'

// The Reserve part of a public list's Thing dialog. What it offers follows
// the server's answer: Reserve while some are left, "Reserved by you · Undo"
// for what this browser's key holds, "Already reserved" once others hold all.
const props = defineProps<{
  thing: PublicThing
  mode: 'shown' | 'surprise'
  busy: boolean
  failure: string
  /** This browser's key for the list, shown as its recovery code once it holds something. */
  code: string | null
  /** The code is shown open right after the browser's first reservation on the list. */
  codeOpen: boolean
  pageUrl: string
}>()
const emit = defineEmits<{ reserve: [count: number, name: string]; undo: [] }>()

const NAME_MAX = 40
const name = ref('')
const count = ref<number | null>(1)
const wanted = computed(() => props.thing.wanted ?? 1)
const mine = computed(() => props.thing.mine ?? 0)
// What is left for this visitor: theirs counts as theirs to change.
const left = computed(() => Math.max(wanted.value - (props.thing.reserved ?? 0) + mine.value, 0))
watch(
  () => props.thing.ref,
  () => {
    count.value = 1
  },
)
const note = computed(() =>
  props.mode === 'shown'
    ? "The list's owner sees what's reserved"
    : "The list's owner doesn't see who reserved it",
)
const showCode = ref(false)

function reserve() {
  const asked = Math.min(Math.max(Math.round(count.value ?? 1), 1), left.value)
  pressed = true
  said.value = ''
  emit('reserve', asked, name.value.trim())
}
function undo() {
  pressed = true
  said.value = ''
  emit('undo')
}

// The button pressed goes, or is off while the server answers, and lets go of
// the focus: once answered it goes to what stands there now (the reservation,
// its Undo and the code next; Reserve again after an Undo or a refusal). What
// happened is said too, with the code to keep, which only the eye would find.
const box = useTemplateRef<HTMLElement>('box')
const mineLine = useTemplateRef<HTMLElement>('mineLine')
const reserveButton = useTemplateRef<ComponentPublicInstance | null>('reserveButton')
const said = ref('')
let pressed = false
watch(
  () => props.busy,
  (busy) => {
    if (busy || !pressed) return
    pressed = false
    const focused = document.activeElement
    if (!focused || focused === document.body || box.value?.contains(focused)) {
      const next = mineLine.value ?? (reserveButton.value?.$el as HTMLElement | undefined)
      ;(next ?? box.value)?.focus()
    }
    // A failure is said by its own notice.
    if (props.failure) return
    if (!mine.value) said.value = 'Not reserved by you any more.'
    else if (props.code && props.codeOpen)
      said.value = `Reserved by you. Your code for this list, to keep: ${formatCode(props.code)}`
    else said.value = 'Reserved by you.'
  },
  { flush: 'post' },
)
</script>

<template>
  <div ref="box" class="p-reserve" tabindex="-1" data-testid="reserve-box">
    <template v-if="mine > 0">
      <p ref="mineLine" class="p-reserve__mine" tabindex="-1">
        <span class="t-strong">
          {{ wanted > 1 ? `You reserved ${mine} of ${wanted}` : 'Reserved by you' }}
        </span>
        <span aria-hidden="true"> · </span>
        <Button variant="quiet" size="small" :loading="busy" @click="undo">Undo</Button>
      </p>
      <RecoveryCode v-if="code && (codeOpen || showCode)" :code="code" :page-url="pageUrl" />
      <Button v-else-if="code" variant="quiet" size="small" @click="showCode = true">
        Show my code for this list
      </Button>
    </template>
    <template v-else-if="thing.reservable && left > 0">
      <Field v-if="mode === 'shown'" label="Your name (optional)">
        <TextInput
          v-model="name"
          :maxlength="NAME_MAX"
          placeholder="Left empty, you stay anonymous"
          aria-label="Your name (optional)"
        />
      </Field>
      <Field v-if="left > 1" label="How many">
        <NumberInput
          v-model="count"
          :min="1"
          :max="left"
          stepper
          decrease-label="One fewer"
          increase-label="One more"
        />
      </Field>
      <Button
        ref="reserveButton"
        size="large"
        class="p-reserve__button"
        :loading="busy"
        @click="reserve"
      >
        Reserve
      </Button>
      <span class="p-reserve__note">{{ note }}</span>
    </template>
    <p v-else-if="(thing.reserved ?? 0) > 0" class="p-reserve__taken t-muted"> Already reserved </p>
    <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    <span class="p-reserve__said" role="status">{{ said }}</span>
  </div>
</template>

<style scoped>
.p-reserve {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 10px;
  align-self: stretch;
}
.p-reserve__mine {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  margin: 0;
  color: var(--color-text-strong);
}
/* Focused as the reservation is made: the kit's own ring is for controls. */
.p-reserve:focus,
.p-reserve__mine:focus {
  outline: none;
}
.p-reserve__mine:focus-visible {
  border-radius: 6px;
  box-shadow: 0 0 0 2px var(--color-brand);
}
/* Only said, not shown: the box's words say it to the eye. */
.p-reserve__said {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
.p-reserve__button {
  width: 100%;
}
.p-reserve__note {
  color: var(--color-text-muted);
  font-size: 13px;
  text-align: center;
}
.p-reserve__taken {
  margin: 0;
}
</style>
