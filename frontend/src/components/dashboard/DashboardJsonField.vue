<script setup lang="ts">
import { defineAsyncComponent, ref } from 'vue'
import { Button, Loading } from '@inator3000/ui-kit/v2'

// Dashboard pages or classes as YAML text: the kit's code field (its syntax
// in colour, blocks folded from the gutter, line numbers), loaded only when
// a dialog shows it, with Format and what the dialog adds (a file to read)
// above it.
defineProps<{
  label: string
  hint: string
  placeholder?: string
}>()
const text = defineModel<string>({ required: true })

const CodeEditor = defineAsyncComponent({
  loader: () => import('@inator3000/ui-kit/code-editor').then((module) => module.CodeEditor),
  loadingComponent: Loading,
})

type Editor = { format: () => boolean; focus: () => void }
const editor = ref<Editor | null>(null)

function format() {
  editor.value?.format()
}
</script>

<template>
  <div class="t-json">
    <div class="t-json__tools">
      <span class="t-json__hint">{{ hint }}</span>
      <span class="t-json__actions">
        <slot name="tools" />
        <Button size="small" variant="soft" title="Shift+Alt+F" @click="format">Format</Button>
      </span>
    </div>
    <div class="t-json__frame">
      <CodeEditor
        ref="editor"
        v-model="text"
        :label="label"
        language="yaml"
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
