<script setup lang="ts">
import { defineAsyncComponent, ref } from 'vue'
import { Button, Loading, SegmentedPicker } from '@inator/ui-kit/v2'

// A page, or all of them, as text: the kit's code field (its syntax in
// colour, blocks folded from the gutter, line numbers) in YAML or JSON,
// loaded only when a dialog shows it, with the YAML ⇄ JSON switch, Format
// and what the dialog adds (a file to read) above it. The dialog converts
// the text when the switch moves (`update:language`); the switch is off
// while the text does not read (`switchable`). A `fixed` field has its one
// language and no switch (a classes file is YAML only).
defineProps<{
  label: string
  hint: string
  placeholder?: string
  language: 'yaml' | 'json'
  switchable?: boolean
  fixed?: boolean
}>()
const emit = defineEmits<{ 'update:language': [language: 'yaml' | 'json'] }>()
const text = defineModel<string>({ required: true })

const FORMATS = [
  { value: 'yaml' as const, label: 'YAML' },
  { value: 'json' as const, label: 'JSON' },
]

const CodeEditor = defineAsyncComponent({
  loader: () => import('@inator/ui-kit/code-editor').then((module) => module.CodeEditor),
  loadingComponent: Loading,
})

type Editor = { format: () => boolean; focus: () => void }
const editor = ref<Editor | null>(null)

function format() {
  editor.value?.format()
}

function pick(value: string | number | null) {
  if (value === 'yaml' || value === 'json') emit('update:language', value)
}
</script>

<template>
  <div class="t-json">
    <div class="t-json__tools">
      <span class="t-json__hint">{{ hint }}</span>
      <span class="t-json__actions">
        <slot name="tools" />
        <SegmentedPicker
          v-if="!fixed"
          :model-value="language"
          :options="FORMATS"
          size="small"
          fit="content"
          aria-label="Text format"
          :disabled="!switchable"
          :title="switchable ? undefined : 'Fix the text first: it is converted as it reads'"
          @update:model-value="pick"
        />
        <Button size="small" variant="soft" title="Shift+Alt+F" @click="format">Format</Button>
      </span>
    </div>
    <div class="t-json__frame">
      <CodeEditor
        ref="editor"
        v-model="text"
        :label="label"
        :language="language"
        :placeholder="placeholder ?? ''"
      />
    </div>
  </div>
</template>

<style scoped>
.t-json {
  display: grid;
  gap: 6px;
  min-width: 0;
}
.t-json__tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  min-height: 32px;
}
.t-json__hint {
  min-width: 0;
  color: var(--color-text-muted);
  font-family: var(--ik-font-mono);
  font-size: 12px;
}
.t-json__actions {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}
/* The field scrolls inside this box, both ways: a long line never widens
   the dialog. */
.t-json__frame {
  height: min(56vh, 520px);
  min-width: 0;
}
</style>
