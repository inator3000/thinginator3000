<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import {
  Button,
  CardRows,
  Checkbox,
  FormStack,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  Row,
  SectionHeader,
  SegmentedPicker,
  requestFailureMessage,
} from '@inator3000/ui-kit/v2'
import { isApiError } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type {
  BuiltinBlock,
  BuiltinFieldChoice,
  ClassConflictChoice,
  ClassImported,
  ClassImportPreview,
} from '../api/contracts'
import { CLASS_FILE_ACCEPT, importProblem, readClassFile } from '../lib/classFile'
import { loadDataFormat } from '../lib/dataFormat'
import DashboardJsonField from './dashboard/DashboardJsonField.vue'

// Classes → Import: a classes file (YAML, from a file or pasted),
// then the server's preview: the classes it adds, and each class whose key
// the workspace has, to Replace, Keep both (under a free name) or Skip;
// and each field the file gives a built-in class: already here (nothing to
// ask), new (Add or Skip) or one the class cannot take (skipped, with why).
// Import saves it all in one go, or nothing when the server refuses a part.
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ imported: [result: ClassImported] }>()

const PLACEHOLDER =
  'kind: classes\nversion: 1\nclasses:\n  - name: Server\n    fields:\n      - name: CPU\n        type: text'
const CHOICES: { value: ClassConflictChoice; label: string }[] = [
  { value: 'replace', label: 'Replace' },
  { value: 'keep_both', label: 'Keep both' },
  { value: 'skip', label: 'Skip' },
]
const FIELD_CHOICES: { value: BuiltinFieldChoice; label: string }[] = [
  { value: 'add', label: 'Add' },
  { value: 'skip', label: 'Skip' },
]

const codec = shallowRef<Awaited<ReturnType<typeof loadDataFormat>> | null>(null)
const text = ref('')
const loading = ref(false)
const busy = ref(false)
const failure = ref('')
const failureLine = ref<number | undefined>()
const picker = ref<HTMLInputElement | null>(null)
// The server's preview of the text as it was sent; editing the text again drops it.
const preview = ref<ClassImportPreview | null>(null)
const sent = ref<unknown>(null)
const choices = ref<Record<string, ClassConflictChoice>>({})
// Add or Skip for each new field of a built-in class, by `block.key`.
const fieldChoices = ref<Record<string, BuiltinFieldChoice>>({})
const builtinOrder = ref(true)

const read = computed(() =>
  codec.value ? readClassFile(codec.value, text.value) : { problem: '' },
)
const readProblem = computed(() => ('problem' in read.value ? read.value.problem : ''))

const title = computed(() => (preview.value ? 'Import classes: preview' : 'Import classes'))
const subtitle = computed(() => {
  const shown = preview.value
  if (!shown) return 'A .classes.yaml file, or pasted: the classes’ fields, no things'
  const made = shown.create.length
  const clash = shown.conflicts.length
  return [
    `${made} will be created`,
    ...(clash ? [`${clash} ${clash === 1 ? 'conflict' : 'conflicts'}`] : []),
  ].join(', ')
})
const nothing = computed(
  () =>
    !!preview.value &&
    !preview.value.create.length &&
    !preview.value.builtin.length &&
    preview.value.conflicts.every((one) => choices.value[one.key] === 'skip'),
)

watch(show, (shown) => void (shown && open()), { immediate: true })

async function open() {
  text.value = ''
  failure.value = ''
  failureLine.value = undefined
  preview.value = null
  sent.value = null
  choices.value = {}
  fieldChoices.value = {}
  builtinOrder.value = true
  loading.value = true
  try {
    codec.value = await loadDataFormat()
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The editor could not be loaded')
  } finally {
    loading.value = false
  }
}

watch(text, () => {
  failure.value = ''
  failureLine.value = undefined
})

async function readFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !codec.value) return
  text.value = await file.text()
}

function fieldKey(block: BuiltinBlock, key: string) {
  return `${block}.${key}`
}

/** Each new field of the preview's built-in classes: its choice kept, else Add. */
function newFields(
  shown: ClassImportPreview,
  kept: Record<string, BuiltinFieldChoice>,
): Record<string, BuiltinFieldChoice> {
  return Object.fromEntries(
    shown.builtin.flatMap((block) =>
      block.fields
        .filter((one) => one.state === 'new')
        .map((one) => {
          const key = fieldKey(block.block, one.key)
          return [key, kept[key] ?? ('add' as const)]
        }),
    ),
  )
}

function refusal(error: unknown, fallback: string) {
  const found = importProblem(error, text.value, codec.value, fallback)
  failure.value = found.message || requestFailureMessage(error, fallback)
  failureLine.value = found.line
}

async function look() {
  const result = read.value
  if (!('value' in result) || busy.value) return
  busy.value = true
  failure.value = ''
  try {
    const shown = await api.previewClassImport(result.value)
    sent.value = result.value
    choices.value = Object.fromEntries(shown.conflicts.map((one) => [one.key, 'skip' as const]))
    fieldChoices.value = newFields(shown, {})
    preview.value = shown
  } catch (error) {
    refusal(error, 'The file could not be read')
  } finally {
    busy.value = false
  }
}

async function apply() {
  if (!preview.value || busy.value) return
  busy.value = true
  failure.value = ''
  try {
    const resolutions = Object.fromEntries(
      preview.value.conflicts.map((one) => [
        one.key,
        { choice: choices.value[one.key] ?? 'skip', updated_at: one.updated_at },
      ]),
    )
    const fields = Object.fromEntries(
      preview.value.builtin.map((block) => [
        block.block,
        Object.fromEntries(
          block.fields
            .filter((one) => one.state === 'new')
            .map((one) => [one.key, fieldChoices.value[fieldKey(block.block, one.key)] ?? 'add']),
        ),
      ]),
    )
    const done = await api.importClasses(sent.value, resolutions, builtinOrder.value, fields)
    emit('imported', done)
    // Imported: nothing left to lose by closing.
    text.value = ''
    show.value = false
  } catch (error) {
    if (isApiError(error) && error.status === 409 && preview.value) {
      // A class of a key in the file was added meanwhile: look again.
      try {
        const again = await api.previewClassImport(sent.value)
        choices.value = Object.fromEntries(
          again.conflicts.map((one) => [one.key, choices.value[one.key] ?? 'skip']),
        )
        fieldChoices.value = newFields(again, fieldChoices.value)
        preview.value = again
      } catch {
        // The refusal below says what to do.
      }
    }
    refusal(error, 'Nothing could be imported')
  } finally {
    busy.value = false
  }
}

function back() {
  preview.value = null
  failure.value = ''
  failureLine.value = undefined
}

function things(count: number) {
  return count === 1 ? '1 thing' : `${count} things`
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="title"
    :subtitle="subtitle"
    size="wide"
    :busy="busy"
    :dirty="!!text"
  >
    <Loading v-if="loading" label="Loading…" />
    <FormStack v-else-if="!preview">
      <DashboardJsonField
        v-model="text"
        label="Classes as YAML"
        hint="kind: classes · version: 1"
        :placeholder="PLACEHOLDER"
      >
        <template #tools>
          <input
            ref="picker"
            type="file"
            :accept="CLASS_FILE_ACCEPT"
            class="c-import__file"
            aria-label="Classes file"
            @change="readFile"
          >
          <Button size="small" variant="soft" @click="picker?.click()">Choose file…</Button>
        </template>
      </DashboardJsonField>
      <InlineNotice
        v-if="readProblem"
        tone="error"
        role="alert"
        title="Not a classes file yet"
        :message="readProblem"
      />
    </FormStack>
    <FormStack v-else>
      <section v-if="preview.create.length" class="c-import__group" aria-label="New classes">
        <SectionHeader title="New" :hint="String(preview.create.length)" size="sm" />
        <CardRows>
          <Row v-for="one in preview.create" :key="one.key" :interactive="false">
            <span class="t-line t-strong">{{ one.name }}</span>
          </Row>
        </CardRows>
      </section>
      <section v-if="preview.conflicts.length" class="c-import__group" aria-label="Conflicts">
        <SectionHeader title="Already here" :hint="String(preview.conflicts.length)" size="sm" />
        <CardRows>
          <Row v-for="one in preview.conflicts" :key="one.key" :interactive="false">
            <span class="t-line t-strong">{{ one.name }}</span>
            <span class="t-meta">
              <span class="t-line"
                >Yours: {{ one.existing_name }} · {{ things(one.things_count) }}</span
              >
            </span>
            <span
              v-if="choices[one.key] === 'replace' && one.replace_drops.length"
              class="t-meta c-import__warn"
            >
              Replace deletes {{ one.replace_drops.join(', ') }} and the values things hold in
              {{ one.replace_drops.length === 1 ? 'it' : 'them' }}
            </span>
            <span v-else-if="choices[one.key] === 'keep_both'" class="t-meta">
              Added as “{{ one.keep_both_name }}”
            </span>
            <template #trailing>
              <SegmentedPicker
                v-model="choices[one.key]"
                :options="CHOICES"
                size="small"
                fit="content"
                :aria-label="`${one.name}: what to do`"
              />
            </template>
          </Row>
        </CardRows>
      </section>
      <section
        v-for="block in preview.builtin.filter((one) => one.fields.length)"
        :key="block.block"
        class="c-import__group"
        :aria-label="`${block.name}: fields`"
      >
        <SectionHeader :title="block.name" :hint="String(block.fields.length)" size="sm" />
        <CardRows>
          <Row v-for="one in block.fields" :key="one.key" :interactive="false">
            <span class="t-line t-strong">{{ one.name }}</span>
            <span v-if="one.state === 'here'" class="t-meta">Already here</span>
            <span v-else-if="one.state === 'clash'" class="t-meta c-import__warn">
              Skipped: {{ one.reason }}
            </span>
            <span v-else class="t-meta">New field</span>
            <template v-if="one.state === 'new'" #trailing>
              <SegmentedPicker
                v-model="fieldChoices[fieldKey(block.block, one.key)]"
                :options="FIELD_CHOICES"
                size="small"
                fit="content"
                :aria-label="`${block.name} → ${one.name}: add or skip`"
              />
            </template>
          </Row>
        </CardRows>
      </section>
      <Checkbox
        v-if="preview.builtin.length"
        v-model="builtinOrder"
        :description="
          preview.builtin.some((one) => one.unknown.length)
            ? `Fields this workspace does not have are left out: ${preview.builtin
                .flatMap((one) => one.unknown)
                .join(', ')}`
            : undefined
        "
      >
        Set the field order of {{ preview.builtin.map((one) => one.name).join(' and ') }}
      </Checkbox>
      <p v-if="nothing" class="t-meta">Nothing to import: every class is skipped.</p>
    </FormStack>
    <LoadFailure v-if="failure && !codec" :message="failure" @retry="open" />
    <InlineNotice
      v-else-if="failure"
      tone="error"
      role="alert"
      :title="failureLine ? `Line ${failureLine}` : undefined"
      :message="failure"
    />
    <template #footer="{ requestClose }">
      <ModalFooter>
        <template v-if="preview" #meta>
          <Button :disabled="busy" @click="back">Back</Button>
        </template>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button
          v-if="!preview"
          variant="primary"
          :disabled="loading || !('value' in read)"
          :loading="busy"
          @click="look"
        >
          Preview
        </Button>
        <Button v-else variant="primary" :disabled="nothing" :loading="busy" @click="apply">
          Import
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.c-import__file {
  display: none;
}
.c-import__group {
  display: grid;
  gap: 8px;
}
.c-import__warn {
  color: var(--color-danger);
}
</style>
