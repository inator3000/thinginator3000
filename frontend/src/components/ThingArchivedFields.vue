<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button, Icon, InlineNotice, useConfirmAction, useToast } from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { ArchivedValue, Thing } from '../api/contracts'
import { useCanEdit } from '../lib/editMode'
import { formatDate } from '../lib/things'
import { saveFailureMessage } from '../lib/saveFailure'

// Values the Thing kept from fields it lost (its class removed or deleted, the
// field deleted, its type changed): a quiet folded section under its fields,
// name → value with when and why. Restore puts one back into the Thing's field
// of its name (offered only where one reads it), Delete drops it for good.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ changed: [thing: Thing] }>()
const canEdit = useCanEdit()
const confirmAction = useConfirmAction()
const toast = useToast()
const open = ref(false)
const busy = ref<string | null>(null)
const failure = ref('')
// A Thing read from a server before archived values: none.
const values = computed(() => props.thing.archived_values ?? [])

function shown(item: ArchivedValue): string {
  if (item.type === 'boolean') return item.value === 'true' ? 'Yes' : 'No'
  if (item.type === 'date') return formatDate(item.value)
  return item.unit ? `${item.value} ${item.unit}` : item.value
}

/** Why it was archived, in the page's words. */
function archivedWhy(item: ArchivedValue): string {
  switch (item.reason) {
    case 'class_removed':
      return `class ${item.class_name} removed`
    case 'class_deleted':
      return `class ${item.class_name} deleted`
    case 'field_deleted':
      return `field ${item.field_name} deleted`
    case 'type_changed':
      return 'type changed'
    case 'option_removed':
      return 'option removed'
    default:
      return 'archived'
  }
}

async function restore(item: ArchivedValue) {
  const target = item.restore
  if (!target) return
  if (target.current !== null) {
    const yes = await confirmAction({
      title: `Restore ${item.field_name}?`,
      content: `${target.class_name} · ${target.field_name} holds ${target.current} now: restoring puts ${shown(item)} in its place.`,
      confirmLabel: 'Restore',
    })
    if (!yes) return
  }
  await run(item, () => api.restoreArchivedValue(props.thing.id, item.id), 'restored')
}

async function remove(item: ArchivedValue) {
  const yes = await confirmAction({
    title: `Delete archived ${item.field_name}?`,
    content: `${shown(item)} goes for good; the history still names it.`,
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  await run(item, () => api.deleteArchivedValue(props.thing.id, item.id), 'deleted')
}

async function run(item: ArchivedValue, call: () => Promise<Thing>, done: string) {
  busy.value = item.id
  failure.value = ''
  try {
    emit('changed', await call())
    toast.success(`${item.field_name} ${done}`)
  } catch (error) {
    failure.value = saveFailureMessage(error, `${item.field_name} could not be ${done}`)
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <section v-if="values.length" class="t-archived" aria-label="Archived fields">
    <button
      type="button"
      class="t-archived__toggle"
      :aria-expanded="open"
      aria-controls="thing-archived-fields"
      @click="open = !open"
    >
      <Icon name="expand" :size="16" />
      Archived fields ({{ values.length }})
    </button>
    <div v-if="open" id="thing-archived-fields" class="t-archived__body">
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <ul class="t-archived__list">
        <li v-for="item in values" :key="item.id" class="t-archived__row">
          <div class="t-archived__text">
            <span class="t-archived__value">
              <span class="t-archived__name">{{ item.field_name }}</span>
              → {{ shown(item) }}
            </span>
            <span class="t-archived__meta">
              {{ formatDate(item.archived_at) }}
              · {{ archivedWhy(item) }}
            </span>
          </div>
          <div v-if="canEdit" class="t-archived__actions">
            <Button
              v-if="item.restore"
              size="small"
              :loading="busy === item.id"
              :disabled="busy !== null"
              :aria-label="`Restore ${item.field_name} into ${item.restore.class_name}`"
              @click="restore(item)"
              >Restore</Button
            >
            <Button
              size="small"
              variant="ghost"
              :disabled="busy !== null"
              :aria-label="`Delete archived ${item.field_name}`"
              @click="remove(item)"
              >Delete</Button
            >
          </div>
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.t-archived {
  display: grid;
  gap: 8px;
}
.t-archived__toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  justify-self: start;
  padding: 4px 0;
  border: 0;
  background: none;
  color: var(--color-text-muted);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
/* The chevron points down while folded, up while open. */
.t-archived__toggle :deep(svg) {
  transition: transform 0.15s ease;
}
.t-archived__toggle[aria-expanded='true'] :deep(svg) {
  transform: rotate(180deg);
}
@media (prefers-reduced-motion: reduce) {
  .t-archived__toggle :deep(svg) {
    transition: none;
  }
}
.t-archived__toggle:hover {
  color: var(--color-text);
}
.t-archived__body {
  display: grid;
  gap: 8px;
}
.t-archived__list {
  display: grid;
  gap: 2px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-archived__row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px 12px;
  padding: 6px 0;
  border-top: 1px solid var(--color-border);
}
.t-archived__text {
  display: grid;
  gap: 2px;
  min-width: 0;
}
.t-archived__value {
  overflow-wrap: anywhere;
  font-size: 14px;
}
.t-archived__name {
  color: var(--color-text-muted);
}
.t-archived__meta {
  color: var(--color-text-muted);
  font-size: 12px;
}
.t-archived__actions {
  display: flex;
  gap: 4px;
}
</style>
