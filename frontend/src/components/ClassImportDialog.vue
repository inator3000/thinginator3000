<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import {
  Button,
  Checkbox,
  FormStack,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
  SegmentedPicker,
  requestFailureMessage,
} from '@inator/ui-kit/v2'
import { isApiError } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { ClassConflictChoice, ClassImported, ClassImportPreview } from '../api/contracts'
import {
  CLASS_FILE_ACCEPT,
  type ClassFileFormat,
  importProblem,
  readClassFile,
} from '../lib/classFile'
import { loadDataFormat } from '../lib/dataFormat'
import DashboardJsonField from './dashboard/DashboardJsonField.vue'

// Classes → Import: a classes file (YAML or JSON, from a file or pasted),
// then the server's preview: the classes it adds, and each class whose key
// the workspace has, to Replace, Keep both (under a free name) or Skip.
// Import saves it all in one go, or nothing when the server refuses a part.
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ imported: [result: ClassImported] }>()

const FORMAT_NAME = { yaml: 'YAML', json: 'JSON' }
const PLACEHOLDER = {
  yaml: 'kind: classes\nversion: 1\nclasses:\n  - name: Server\n    fields:\n      - name: CPU\n        type: text',
  json: '{ "kind": "classes", "version": 1, "classes": [ … ] }',
}
const CHOICES: { value: ClassConflictChoice; label: string }[] = [
  { value: 'replace', label: 'Replace' },
  { value: 'keep_both', label: 'Keep both' },
  { value: 'skip', label: 'Skip' },
]

const codec = shallowRef<Awaited<ReturnType<typeof loadDataFormat>> | null>(null)
const text = ref('')
const format = ref<ClassFileFormat>('yaml')
const loading = ref(false)
const busy = ref(false)
const failure = ref('')
const failureLine = ref<number | undefined>()
const picker = ref<HTMLInputElement | null>(null)
// The server's preview of the text as it was sent; editing the text again drops it.
const preview = ref<ClassImportPreview | null>(null)
const sent = ref<unknown>(null)
const choices = ref<Record<string, ClassConflictChoice>>({})
const builtinOrder = ref(true)

const read = computed(() =>
  codec.value ? readClassFile(codec.value, text.value, format.value) : { problem: '' },
)
const readProblem = computed(() => ('problem' in read.value ? read.value.problem : ''))

const title = computed(() => (preview.value ? 'Import classes: preview' : 'Import classes'))
const subtitle = computed(() => {
  const shown = preview.value
  if (!shown) return 'A .classes.yaml or .json file, or pasted: the classes’ fields, no things'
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
  format.value = 'yaml'
  failure.value = ''
  failureLine.value = undefined
  preview.value = null
  sent.value = null
  choices.value = {}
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

function switchFormat(next: ClassFileFormat) {
  if (!codec.value || next === format.value) return
  const converted = codec.value.convertData(text.value, format.value, next)
  if (!('text' in converted)) return
  text.value = converted.text
  format.value = next
}

async function readFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !codec.value) return
  const raw = await file.text()
  const json = codec.value.parseData(raw, 'json')
  format.value = 'value' in json || /\.json$/i.test(file.name) ? 'json' : 'yaml'
  text.value = raw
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
    const done = await api.importClasses(sent.value, choices.value, builtinOrder.value)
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
        :label="`Classes as ${FORMAT_NAME[format]}`"
        hint="kind: classes · version: 1"
        :placeholder="PLACEHOLDER[format]"
        :language="format"
        :switchable="!readProblem"
        @update:language="switchFormat"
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
        <h3 class="c-import__heading">
          New <span class="t-mono t-muted">{{ preview.create.length }}</span>
        </h3>
        <p class="c-import__names">{{ preview.create.map((one) => one.name).join(', ') }}</p>
      </section>
      <section v-if="preview.conflicts.length" class="c-import__group" aria-label="Conflicts">
        <h3 class="c-import__heading">
          Already here <span class="t-mono t-muted">{{ preview.conflicts.length }}</span>
        </h3>
        <ul class="c-import__conflicts">
          <li v-for="one in preview.conflicts" :key="one.key" class="c-import__conflict">
            <div class="c-import__what">
              <strong>{{ one.name }}</strong>
              <span class="t-meta">
                Yours: {{ one.existing_name }} · {{ things(one.things_count) }}
              </span>
              <span
                v-if="choices[one.key] === 'replace' && one.replace_drops.length"
                class="c-import__warn"
              >
                Replace deletes {{ one.replace_drops.join(', ') }} and the values things hold in
                {{ one.replace_drops.length === 1 ? 'it' : 'them' }}
              </span>
              <span v-else-if="choices[one.key] === 'keep_both'" class="t-meta">
                Added as “{{ one.keep_both_name }}”
              </span>
            </div>
            <SegmentedPicker
              v-model="choices[one.key]"
              :options="CHOICES"
              size="small"
              fit="content"
              :aria-label="`${one.name}: what to do`"
            />
          </li>
        </ul>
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
    <InlineNotice
      v-if="failure"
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
  gap: 6px;
}
.c-import__heading {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.c-import__names {
  margin: 0;
}
.c-import__conflicts {
  display: grid;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.c-import__conflict {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
}
.c-import__what {
  display: grid;
  gap: 2px;
  min-width: 0;
}
.c-import__warn {
  color: var(--color-danger);
  font-size: 12px;
}
</style>
