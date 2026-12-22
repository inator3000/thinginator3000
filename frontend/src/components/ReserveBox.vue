<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button, Field, InlineNotice, NumberInput, TextInput } from '@inator3000/ui-kit/v2'
import type { PublicThing } from '../api/contracts'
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
  emit('reserve', asked, name.value.trim())
}
</script>

<template>
  <div class="p-reserve" data-testid="reserve-box">
    <template v-if="mine > 0">
      <p class="p-reserve__mine" role="status">
        <span class="t-strong">
          {{ wanted > 1 ? `You reserved ${mine} of ${wanted}` : 'Reserved by you' }}
        </span>
        <span aria-hidden="true"> · </span>
        <Button variant="quiet" size="small" :loading="busy" @click="emit('undo')">Undo</Button>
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
      <Button size="large" class="p-reserve__button" :loading="busy" @click="reserve">
        Reserve
      </Button>
      <span class="p-reserve__note">{{ note }}</span>
    </template>
    <p v-else-if="(thing.reserved ?? 0) > 0" class="p-reserve__taken t-muted"> Already reserved </p>
    <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
  </div>
</template>

<style scoped>
.p-reserve {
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
