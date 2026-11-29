<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import {
  Button,
  ComboBox,
  Field,
  FormStack,
  IconPicker,
  InlineNotice,
  Modal,
  ModalFooter,
  requestFailureMessage,
  useToast,
  type IconName,
} from '@inator/ui-kit/v2'
import { api } from '../api/client'
import type { Tag, TagColor, TagPatch } from '../api/contracts'
import { TAG_COLORS } from '../lib/tagLooks'
import { tagAndBelow, tagPathText, tagTree } from '../lib/tagTree'
import TagChip from './TagChip.vue'

// Settings → Tags → Edit: the tag it sits under (another tag, or a new one
// typed in; none: at the top), its icon and its colour (none: the chip's own
// grey). A tag never goes under itself or a tag under it, so those are not
// offered; the server refuses a sixth level and says so here.
// ``workspace``: the workspace the tags are of; every write goes to it, whichever is active.
const props = defineProps<{ tag: Tag | null; tags: readonly Tag[]; workspace: string }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [] }>()
const toast = useToast()

/** First in the icon picker: what a household's tags are most likely about. */
const SUGGESTED_TAG_ICONS: readonly IconName[] = [
  'tag',
  'favourite',
  'flag',
  'tools',
  'power',
  'laptop',
  'monitor',
  'kitchen',
  'clothes',
  'book',
  'gift',
  'car',
  'bike',
  'home',
  'storage',
  'document',
  'photo',
  'archive',
  'lock',
  'shipping',
]

const parent = ref<string | null>(null)
const icon = ref<string | null>(null)
const color = ref<TagColor | null>(null)
const busy = ref(false)
const failure = ref('')

watch(
  () => [show.value, props.tag] as const,
  ([open, tag]) => {
    if (!open || !tag) return
    parent.value = tag.parent_id ?? null
    icon.value = tag.icon ?? null
    color.value = tag.color ?? null
    failure.value = ''
  },
  { immediate: true },
)

const knownIds = computed(() => new Set(props.tags.map((tag) => tag.id)))
const parentOptions = computed(() => {
  if (!props.tag) return []
  const unavailable = tagAndBelow(props.tags, props.tag.id)
  return tagTree(props.tags)
    .filter((node) => !unavailable.has(node.tag.id))
    .map((node) => ({ label: tagPathText(node.path), value: node.tag.id }))
})

const dirty = computed(
  () =>
    !!props.tag &&
    (parent.value !== (props.tag.parent_id ?? null) ||
      icon.value !== (props.tag.icon ?? null) ||
      color.value !== (props.tag.color ?? null)),
)

// One radio group per dialog: Tab reaches the picked colour, the arrow keys move along.
const colorGroup = `t-tag-color-${useId()}`

function pickParent(value: string | string[] | null) {
  parent.value = Array.isArray(value) ? (value[0] ?? null) : value
}

async function save() {
  const tag = props.tag
  if (!tag || busy.value) return
  busy.value = true
  failure.value = ''
  try {
    const pinned = { workspace: false, headers: { 'X-Workspace-ID': props.workspace } }
    let parentId = parent.value
    // Typed in, not one of the tags: a new tag to put this one under.
    if (parentId && !knownIds.value.has(parentId)) {
      parentId = (await api.createTag({ name: parentId }, pinned)).id
    }
    const patch: TagPatch = {}
    if (parentId !== (tag.parent_id ?? null)) patch.parent_id = parentId
    if (icon.value !== (tag.icon ?? null)) patch.icon = icon.value
    if (color.value !== (tag.color ?? null)) patch.color = color.value
    if (Object.keys(patch).length) await api.updateTag(tag.id, patch, pinned)
    toast.success('Tag saved')
    emit('saved')
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The tag could not be saved')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal
    v-model:show="show"
    title="Edit tag"
    :subtitle="tag?.name"
    size="compact"
    :busy="busy"
    :dirty="dirty"
  >
    <form v-if="tag" @submit.prevent="save">
      <FormStack>
        <Field
          label="Under"
          optional
          hint="Filtering by the tag above also finds the things with this one."
        >
          <ComboBox
            :model-value="parent"
            :options="parentOptions"
            filterable
            creatable
            clearable
            placeholder="Nothing: at the top"
            create-text="New tag"
            aria-label="Under"
            @update:model-value="pickParent"
          />
        </Field>
        <Field label="Icon" optional>
          <IconPicker
            v-model="icon"
            default-icon="tag"
            :suggested="SUGGESTED_TAG_ICONS"
            label="Icon"
          />
        </Field>
        <!-- A fieldset, not a label: a click on a swatch picks that swatch only.
             Each swatch is a native radio, drawn as the swatch. -->
        <Field label="Colour" optional group>
          <div class="t-tag-colors">
            <label class="t-tag-color t-tag-color--none" title="No colour">
              <input
                v-model="color"
                class="t-tag-color__input"
                type="radio"
                :name="colorGroup"
                :value="null"
                aria-label="No colour"
              >
            </label>
            <label
              v-for="one in TAG_COLORS"
              :key="one.value"
              class="t-tag-color"
              :style="{ '--t-tag-color': one.css }"
              :title="one.label"
            >
              <input
                v-model="color"
                class="t-tag-color__input"
                type="radio"
                :name="colorGroup"
                :value="one.value"
                :aria-label="one.label"
              >
            </label>
          </div>
        </Field>
        <div class="t-tag-preview">
          <span class="t-tag-preview__label">Looks like</span>
          <TagChip :name="tag.name" :look="{ icon, color }" />
        </div>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :loading="busy" :disabled="!dirty" @click="save">Save</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-tag-colors {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.t-tag-color {
  position: relative;
  box-sizing: border-box;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 2px solid transparent;
  border-radius: 50%;
  background: var(--t-tag-color) content-box;
  outline-offset: 2px;
  cursor: pointer;
}

/* The radio covers its swatch, unseen: the swatch takes its clicks and shows its state. */
.t-tag-color__input {
  position: absolute;
  inset: 0;
  margin: 0;
  opacity: 0;
  cursor: pointer;
}

.t-tag-color:has(.t-tag-color__input:checked) {
  border-color: var(--color-text);
}

.t-tag-color:has(.t-tag-color__input:focus-visible) {
  outline: 2px solid var(--color-brand-ring, var(--color-brand));
}

/* No colour: an empty ring with a stroke through it. */
.t-tag-color--none {
  background:
    linear-gradient(
      135deg,
      transparent calc(50% - 1px),
      var(--color-text-muted) calc(50% - 1px),
      var(--color-text-muted) calc(50% + 1px),
      transparent calc(50% + 1px)
    )
    content-box,
    var(--color-surface-2) content-box;
  box-shadow: inset 0 0 0 1px var(--color-border-strong);
}

.t-tag-preview {
  display: flex;
  align-items: center;
  gap: 10px;
}

.t-tag-preview__label {
  color: var(--color-text-muted);
  font-size: 13px;
}
</style>
