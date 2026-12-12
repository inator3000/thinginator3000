<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { Button, Field, Icon, TextInput } from '@inator3000/ui-kit/v2'
import { emptyOption, OPTION_LENGTH, OPTIONS_MAX, type OptionDraft } from '../lib/classes'

/** A choice field's options in the class editor: one line each, in the order
 * a Thing's menu and a sort show them; moved with ↑ ↓, removed with ×. A
 * renamed option keeps its things (they get the new name on Save). */
const props = withDefaults(
  defineProps<{
    /** The field's name, for the inputs' and buttons' names. */
    fieldName: string
    readonly?: boolean
  }>(),
  { readonly: false },
)
const options = defineModel<OptionDraft[]>({ required: true })
const list = ref<HTMLOListElement | null>(null)

function label(index: number): string {
  return options.value[index]?.text.trim() || `option ${index + 1}`
}

async function focusRow(index: number) {
  await nextTick()
  list.value?.querySelectorAll<HTMLInputElement>('input')[index]?.focus()
}

function move(index: number, by: -1 | 1) {
  const to = index + by
  if (to < 0 || to >= options.value.length) return
  options.value.splice(to, 0, ...options.value.splice(index, 1))
}

function remove(index: number) {
  options.value.splice(index, 1)
  if (options.value.length) void focusRow(Math.min(index, options.value.length - 1))
}

function add() {
  options.value.push(emptyOption())
  void focusRow(options.value.length - 1)
}

// Enter on an option adds the next one, as a list typed line by line.
function onEnter(index: number) {
  if (index === options.value.length - 1 && options.value[index]?.text.trim()) add()
  else void focusRow(index + 1)
}
</script>

<template>
  <Field label="Options" group class="c-options">
    <ol ref="list" class="c-options__list">
      <li v-for="(option, index) in options" :key="option.key" class="c-options__row">
        <TextInput
          v-model="option.text"
          :maxlength="OPTION_LENGTH"
          :readonly="props.readonly"
          placeholder="Option"
          :aria-label="`${fieldName || 'Field'} option ${index + 1}`"
          @keydown.enter.prevent="onEnter(index)"
        />
        <template v-if="!props.readonly">
          <Button
            size="small"
            variant="quiet"
            icon-only
            :disabled="index === 0"
            :aria-label="`Move ${label(index)} up`"
            @click="move(index, -1)"
            ><template #icon><Icon name="up" :size="16" /></template></Button
          >
          <Button
            size="small"
            variant="quiet"
            icon-only
            :disabled="index === options.length - 1"
            :aria-label="`Move ${label(index)} down`"
            @click="move(index, 1)"
            ><template #icon><Icon name="down" :size="16" /></template></Button
          >
          <Button
            size="small"
            variant="quiet"
            icon-only
            :aria-label="`Remove ${label(index)}`"
            @click="remove(index)"
            ><template #icon><Icon name="delete" :size="16" /></template></Button
          >
        </template>
      </li>
    </ol>
    <Button
      v-if="!props.readonly && options.length < OPTIONS_MAX"
      size="small"
      variant="quiet"
      class="c-options__add"
      @click="add"
      ><template #icon><Icon name="add" :size="16" /></template>Add option</Button
    >
  </Field>
</template>

<style scoped>
.c-options__list {
  display: grid;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.c-options__row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto auto;
  align-items: center;
  gap: 2px;
}
.c-options__row > :first-child {
  margin-right: 6px;
}
.c-options__add {
  justify-self: start;
  margin-top: 6px;
}
</style>
