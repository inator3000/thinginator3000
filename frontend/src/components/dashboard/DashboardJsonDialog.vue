<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
  SegmentedPicker,
  requestFailureMessage,
} from '@inator/ui-kit/v2'
import { isApiError } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { DashboardCards, DashboardDefinition, DashboardPage } from '../../api/contracts'

// A page as JSON. Edit JSON (`page` given): the open page's name and cards,
// saved all at once, or nothing when the server finds a problem; each problem
// is named under the editor with the card it is in. Import (no `page`): a
// definition pasted or read from a file becomes a new page, shared or just
// for me; no page there is changed.
const props = defineProps<{ page?: DashboardPage | null; canAddShared: boolean }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [cards: DashboardCards]; imported: [page: DashboardPage] }>()

type Problem = { at: string; message: string }

const PLACEHOLDER = '{ "version": 1, "name": "Garage", "cards": [ … ] }'

const SCOPES = [
  { value: 'shared', label: 'Shared' },
  { value: 'personal', label: 'Just for me' },
]

const text = ref('')
const loaded = ref('')
// The definition Edit JSON was given: Save overwrites only that page.
const read = ref<DashboardDefinition | null>(null)
const stale = ref(false)
const loading = ref(false)
const saving = ref(false)
const failure = ref('')
const problems = ref<Problem[]>([])
const scope = ref<'shared' | 'personal'>('personal')
const editor = ref<HTMLTextAreaElement | null>(null)
const gutter = ref<HTMLElement | null>(null)
const picker = ref<HTMLInputElement | null>(null)

const editing = computed(() => Boolean(props.page))
// Edit JSON saves only over the page it read: until then there is nothing to save.
const unread = computed(() => editing.value && !read.value)
const lines = computed(() => Math.max(1, text.value.split('\n').length))

/** The text as JSON, or where it stops being JSON ("Line 4: …"). */
const parsed = computed<{ value: unknown } | { problem: string }>(() => {
  if (!text.value.trim()) return { problem: '' }
  try {
    return { value: JSON.parse(text.value) }
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    const at = /position (\d+)/.exec(message)
    const line = at ? text.value.slice(0, Number(at[1])).split('\n').length : null
    // "… in JSON at position 37 (line 3 column 5)": the line says where.
    const plain = message.replace(/ in JSON at position \d+.*$|\s*\(line \d+ column \d+\)$/, '')
    return { problem: line ? `Line ${line}: ${plain}` : plain }
  }
})
const syntax = computed(() => ('problem' in parsed.value ? parsed.value.problem : ''))

watch(show, (shown) => void (shown && open()), { immediate: true })

async function open() {
  failure.value = ''
  problems.value = []
  stale.value = false
  read.value = null
  scope.value = props.canAddShared ? 'shared' : 'personal'
  text.value = ''
  loaded.value = ''
  const page = props.page
  if (!page) return
  loading.value = true
  try {
    read.value = await api.dashboardDefinition(page.id)
    text.value = `${JSON.stringify(read.value, null, 2)}\n`
    loaded.value = text.value
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The page could not be read')
  } finally {
    loading.value = false
  }
}

/** "Card 3 “RAM” · tile 2 · query": where a problem is, said as the page has it. */
function where(loc: unknown[], value: unknown): string {
  const path = loc.filter((part) => part !== 'body' && part !== 'definition')
  if (path[0] !== 'cards' || typeof path[1] !== 'number') return path.join(' · ') || 'The page'
  const cards = (value as { cards?: unknown[] } | null)?.cards
  const card = (Array.isArray(cards) ? cards[path[1]] : null) as Record<string, unknown> | null
  const name = card?.title ?? card?.builtin_key
  const head = `Card ${path[1] + 1}${typeof name === 'string' ? ` “${name}”` : ''}`
  // A card's shape is checked by its kind, which comes first ("query ·
  // aggregate"); the card's own search, "query", stays.
  const inside = path.length > 3 && path[2] === card?.kind ? path.slice(3) : path.slice(2)
  // ["tiles", 1, "field"] → "tile 2 · field"
  const rest: string[] = []
  for (const part of inside) {
    if (typeof part === 'number' && rest.at(-1) === 'tiles')
      rest[rest.length - 1] = `tile ${part + 1}`
    else rest.push(String(part))
  }
  return [head, ...rest].join(' · ')
}

function refused(error: unknown, value: unknown): Problem[] | null {
  if (!isApiError(error) || error.status !== 422) return null
  const detail = (error.body as { detail?: unknown } | null)?.detail
  if (!Array.isArray(detail)) return null
  return detail.map((item: { loc?: unknown[]; msg?: string }) => ({
    at: where(item.loc ?? [], value),
    message: item.msg ?? '',
  }))
}

async function save() {
  const result = parsed.value
  if (!('value' in result) || saving.value) return
  saving.value = true
  failure.value = ''
  problems.value = []
  try {
    if (props.page) {
      if (!read.value) return
      emit('saved', await api.saveDashboardDefinition(props.page.id, read.value, result.value))
    } else {
      emit('imported', await api.importDashboard({ scope: scope.value, definition: result.value }))
    }
    show.value = false
  } catch (error) {
    const found = refused(error, result.value)
    if (found) problems.value = found
    else if (isApiError(error) && error.status === 409) stale.value = true
    else failure.value = requestFailureMessage(error, 'The page could not be saved')
  } finally {
    saving.value = false
  }
}

async function readFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  text.value = await file.text()
  problems.value = []
}

function follow() {
  if (gutter.value && editor.value) gutter.value.scrollTop = editor.value.scrollTop
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="editing ? `Edit “${page?.name}” as JSON` : 'Import a page'"
    :subtitle="
      editing
        ? 'Its name and cards, saved all at once'
        : 'From a .dashboard.json file or pasted; it becomes a new page'
    "
    size="wide"
    :busy="saving"
    :dirty="text !== loaded"
  >
    <Loading v-if="loading" label="Loading…" />
    <FormStack v-else>
      <Field v-if="!editing && canAddShared" label="New page">
        <SegmentedPicker v-model="scope" :options="SCOPES" aria-label="New page" fit="equal" />
      </Field>
      <div class="t-json">
        <div class="t-json__tools">
          <span class="t-json__hint">version 1 · cards in their order</span>
          <template v-if="!editing">
            <input
              ref="picker"
              type="file"
              accept=".json,application/json"
              class="t-json__file"
              aria-label="Dashboard file"
              @change="readFile"
            >
            <Button size="small" variant="soft" @click="picker?.click()">Choose file…</Button>
          </template>
        </div>
        <div class="t-json__frame">
          <pre ref="gutter" class="t-json__gutter" aria-hidden="true">{{
            Array.from({ length: lines }, (_, index) => index + 1).join('\n')
          }}</pre>
          <textarea
            ref="editor"
            v-model="text"
            class="t-json__text"
            aria-label="Page as JSON"
            spellcheck="false"
            autocapitalize="off"
            autocomplete="off"
            wrap="off"
            :placeholder="editing ? '' : PLACEHOLDER"
            @scroll="follow"
          />
        </div>
      </div>
      <InlineNotice v-if="syntax" tone="error" role="alert" title="Not JSON" :message="syntax" />
      <InlineNotice
        v-if="problems.length"
        tone="error"
        role="alert"
        :title="problems.length === 1 ? 'One problem, nothing saved' : `${problems.length} problems, nothing saved`"
      >
        <ul class="t-json__problems" aria-label="Problems">
          <li v-for="(one, index) in problems" :key="index">
            <strong>{{ one.at }}</strong>: {{ one.message }}
          </li>
        </ul>
      </InlineNotice>
      <InlineNotice
        v-if="stale"
        tone="error"
        role="alert"
        title="The page changed, nothing saved"
        message="Someone changed it after it was opened here. Reload it to edit the page as it is now; the edits here are dropped."
      >
        <template #actions>
          <Button size="small" variant="soft" @click="open">Reload</Button>
        </template>
      </InlineNotice>
      <InlineNotice v-if="failure" tone="error" role="alert" :message="failure">
        <template v-if="unread" #actions>
          <Button size="small" variant="soft" @click="open">Reload</Button>
        </template>
      </InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="saving" @click="requestClose">Cancel</Button>
        <Button
          variant="primary"
          :disabled="loading || stale || unread || !('value' in parsed)"
          :loading="saving"
          @click="save"
        >
          {{ editing ? 'Save' : 'Import' }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-json {
  display: grid;
  gap: 6px;
}
.t-json__tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 32px;
}
.t-json__hint {
  color: var(--color-text-muted);
  font-family: var(--ik-font-mono);
  font-size: 12px;
}
.t-json__file {
  display: none;
}
.t-json__frame {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  height: min(56vh, 520px);
  border: 1px solid var(--color-border);
  border-radius: var(--ik-control-radius, 8px);
  background: var(--color-surface-inset);
  overflow: hidden;
}
/* The textarea draws no outline of its own: the frame takes the kit's focus
   boundary, as a TextArea's control does. */
.t-json__frame:focus-within {
  border-color: var(--color-brand, var(--color-border));
  box-shadow: 0 0 0 2px
    color-mix(in srgb, var(--color-brand, var(--color-text-muted)) 16%, transparent);
}
.t-json__gutter,
.t-json__text {
  margin: 0;
  padding: 10px 8px;
  font-family: var(--ik-font-mono);
  font-size: 13px;
  line-height: 20px;
}
.t-json__gutter {
  overflow: hidden;
  min-width: 3ch;
  color: var(--color-text-dim);
  text-align: right;
  user-select: none;
  border-right: 1px solid var(--color-border);
}
.t-json__text {
  width: 100%;
  height: 100%;
  border: 0;
  resize: none;
  outline: none;
  color: var(--color-text);
  background: transparent;
  white-space: pre;
  overflow: auto;
  tab-size: 2;
}
.t-json__problems {
  margin: 4px 0 0;
  padding-left: 18px;
}
</style>
