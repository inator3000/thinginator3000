<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  Modal,
  ModalFooter,
  Select,
  ToggleField,
} from '@inator3000/ui-kit/v2'
import {
  FIELD_TYPE_LABELS,
  type FieldDraft,
  type FieldSource,
  sameSource,
  type SourceChoice,
} from '../lib/classes'

/** What a source set in Copy or follow leaves on the field. */
export type SourcePicked = {
  copyFrom: FieldSource | null
  copyValues: boolean
  follows: FieldSource | null
}

/** A field's Copy or follow (its ⋮): the field another field's values come
 * from, once on Save into the Things that leave it empty, and on each change
 * from then on. What it sets is saved with the class. */
const props = defineProps<{
  field: FieldDraft
  /** Every field of its type it may take: of its class, of the others, built-in. */
  choices: SourceChoice[]
  /** Another field follows this one: it follows nothing itself (no chains). */
  followed: boolean
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ apply: [picked: SourcePicked] }>()

const picked = ref<string | null>(null)
const copy = ref(false)
const follow = ref(false)
// What the field followed on opening, when that is not what the picker
// shows (a duplicate of a follower copies its original and follows what the
// original follows): Follow off keeps it, on replaces it.
const followsElsewhere = ref<FieldSource | null>(null)

// What the field takes now when `choices` do not list it (another class's
// field, or a built-in class's, whose list did not load): offered as it is,
// under its own class's name, so Done keeps it rather than dropping it.
const kept = ref<SourceChoice | null>(null)
const choices = computed(() => (kept.value ? [...props.choices, kept.value] : props.choices))

const name = computed(() => props.field.name.trim() || 'this field')
const options = computed(() =>
  choices.value.map((choice) => ({
    value: choice.value,
    label: choice.source.name,
    group: choice.group,
  })),
)
const choice = computed(() => choices.value.find((item) => item.value === picked.value) ?? null)

function choiceOf(source: FieldSource | null): string | null {
  return choices.value.find((item) => sameSource(item.source, source))?.value ?? null
}

// A field such a source names is of another class or a built-in block: this
// class's own fields are always listed (a field deleted here drops what
// copied or followed it). A built-in field (`column`) applies to every
// Thing. Whether it follows a field itself is not known here; the server
// refuses a chain on Save, so Follow is left to it.
function keptChoice(source: FieldSource): SourceChoice {
  const group = source.name.split(' → ')[0]?.trim() || 'Set before'
  return {
    value: `kept:${source.field_id ?? ''}:${source.column ?? ''}`,
    source,
    group,
    otherClass: source.field_id !== null,
    followable: true,
  }
}

watch(
  show,
  (open) => {
    if (!open) return
    const field = props.field
    const source = field.copyValues && field.copyFrom ? field.copyFrom : field.follows
    kept.value =
      source && !props.choices.some((item) => sameSource(item.source, source))
        ? keptChoice(source)
        : null
    picked.value = choiceOf(source)
    copy.value = !!field.copyValues && !!field.copyFrom
    follow.value = sameSource(field.follows, source)
    followsElsewhere.value = field.follows && !follow.value ? field.follows : null
  },
  { immediate: true },
)

// No chains: the field others follow follows nothing, a field that follows
// another is copied but not followed.
const followBlocked = computed(() => {
  if (props.followed) return 'Other fields follow this one, so it follows nothing itself'
  // Two lists of options may differ at any time (the server refuses it too).
  if (props.field.type === 'choice')
    return 'A choice field copies values but follows none: the two lists of options may differ'
  if (choice.value && !choice.value.followable)
    return `${choice.value.source.name} follows another field: its values may be copied, not followed`
  return ''
})
const following = computed(() => follow.value && !!choice.value && !followBlocked.value)

const copyHint = computed(() =>
  choice.value?.otherClass
    ? `Once, on Save: things that leave this field empty and have ${choice.value.group} get the value they have there; the others stay empty`
    : 'Once, on Save: things that leave this field empty get the value they have there',
)
const hasSource = computed(
  () => !!props.field.follows || (!!props.field.copyValues && !!props.field.copyFrom),
)

function done() {
  const source = choice.value?.source ?? null
  const copied = copy.value && !!source
  emit('apply', {
    copyFrom: copied ? source : null,
    copyValues: copied,
    follows: following.value ? source : followsElsewhere.value,
  })
  show.value = false
}

function clear() {
  emit('apply', { copyFrom: null, copyValues: false, follows: null })
  show.value = false
}
</script>

<template>
  <Modal v-model:show="show" :title="`Copy or follow: ${name}`" size="compact">
    <FormStack>
      <p class="s-text">
        Values of another {{ FIELD_TYPE_LABELS[field.type].toLowerCase() }} field written into
        {{ name }}: once, or on each change there. Saved with the class.
      </p>
      <Field label="From">
        <Select
          v-model="picked"
          :options="options"
          placeholder="Pick a field"
          aria-label="Copy or follow from"
        />
      </Field>
      <ToggleField
        v-model="copy"
        label="Copy values now"
        :description="copyHint"
        :disabled="!choice"
      />
      <ToggleField
        :model-value="following"
        label="Follow"
        :description="
          followBlocked ||
          'A change there is written here on each thing where this field is empty or held the same value'
        "
        :disabled="!choice || !!followBlocked"
        @update:model-value="(on: boolean) => (follow = on)"
      />
      <p v-if="followsElsewhere && !following" class="s-text">
        It follows <span class="t-strong">{{ followsElsewhere.name }}</span> now; Follow here
        follows the field above instead.
      </p>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button v-if="hasSource" variant="quiet" @click="clear">Clear</Button>
        <Button @click="requestClose">Cancel</Button>
        <Button variant="primary" @click="done">Done</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.s-text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13.5px;
  line-height: 1.45;
}
</style>
