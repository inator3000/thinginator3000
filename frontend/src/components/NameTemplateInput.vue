<script setup lang="ts">
// A class's name template, typed with its tokens: a `{` opens the tokens the
// class offers ({class}, {maker}, its fields…), narrowed by what follows it;
// ↑/↓ pick one, Enter or Tab puts it in, Escape closes the list. The list is
// a panel over the page, as wide as the field: nothing moves around it.
import { computed, nextTick, ref, useId, useTemplateRef } from 'vue'
import { TextInput, useAnchoredPopover } from '@inator3000/ui-kit/v2'
import { TEMPLATE_MAX_LENGTH, tokenKey } from '../lib/nameTemplates'

const model = defineModel<string>({ required: true })
const props = defineProps<{
  /** The tokens offered, as written in braces (`class`, `maker`, `Capacity`…). */
  tokens: readonly string[]
  placeholder?: string
  invalid?: boolean
  describedby?: string
}>()

const listId = useId()
const field = useTemplateRef<HTMLElement>('field')
const panel = useTemplateRef<HTMLElement>('panel')
const caret = ref(0)
const focused = ref(false)
const dismissed = ref(false)
const active = ref(0)

function input(): HTMLInputElement | null {
  return field.value?.querySelector('input') ?? null
}
function control(): HTMLElement | null {
  return field.value?.querySelector<HTMLElement>('.ik-control') ?? null
}

/** The `{` the caret is after, with nothing closing it yet; -1: none. */
const opening = computed(() => {
  const before = model.value.slice(0, caret.value)
  const at = before.lastIndexOf('{')
  return at >= 0 && !before.slice(at).includes('}') ? at : -1
})
const offered = computed(() => {
  if (opening.value < 0) return []
  const typed = tokenKey(model.value.slice(opening.value + 1, caret.value))
  return props.tokens.filter((token) => tokenKey(token).startsWith(typed))
})
const open = computed(() => focused.value && !dismissed.value && offered.value.length > 0)
const activeId = computed(() => (open.value ? `${listId}-${active.value}` : undefined))

const popover = useAnchoredPopover({
  anchor: control,
  popover: panel,
  align: 'start',
  minHeight: 80,
  onDismiss: () => (dismissed.value = true),
  inside: () => [field.value],
})

async function sync() {
  const element = input()
  caret.value = element?.selectionStart ?? model.value.length
  await nextTick()
  if (active.value >= offered.value.length) active.value = 0
  if (open.value && panel.value && control()) {
    panel.value.style.width = `${control()!.getBoundingClientRect().width}px`
    popover.show()
    popover.place()
  } else popover.hide()
}

function onInput() {
  dismissed.value = false
  active.value = 0
  void sync()
}

async function take(token: string) {
  const start = opening.value
  if (start < 0) return
  // What is typed after the `{` up to a closing `}` (if one follows) is replaced.
  const rest = model.value.slice(caret.value)
  const close = rest.match(/^[^{}\s]*\}/)
  const after = close ? rest.slice(close[0].length) : rest
  const inserted = `{${token}}`
  model.value = model.value.slice(0, start) + inserted + after
  const at = start + inserted.length
  await nextTick()
  const element = input()
  element?.focus()
  element?.setSelectionRange(at, at)
  caret.value = at
  void sync()
}

function onKeydown(event: KeyboardEvent) {
  if (!open.value) return
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    const step = event.key === 'ArrowDown' ? 1 : -1
    active.value = (active.value + step + offered.value.length) % offered.value.length
  } else if (event.key === 'Enter' || event.key === 'Tab') {
    event.preventDefault()
    void take(offered.value[active.value])
  } else if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    dismissed.value = true
    void sync()
  }
}

const braced = (token: string) => `{${token}}`

function onFocus() {
  focused.value = true
  void sync()
}
function onBlur() {
  focused.value = false
  dismissed.value = false
  popover.hide()
}
</script>

<template>
  <div
    ref="field"
    class="t-template"
    data-testid="name-template"
    @focusin="onFocus"
    @focusout="onBlur"
  >
    <TextInput
      v-model="model"
      class="t-template__input"
      mono
      :placeholder="placeholder"
      :maxlength="TEMPLATE_MAX_LENGTH"
      autocomplete="off"
      spellcheck="false"
      role="combobox"
      aria-autocomplete="list"
      :aria-expanded="open ? 'true' : 'false'"
      :aria-controls="listId"
      :aria-activedescendant="activeId"
      :aria-invalid="invalid ? 'true' : undefined"
      :aria-describedby="describedby"
      @input="onInput"
      @keydown="onKeydown"
      @click="sync"
      @keyup="sync"
    />
    <div ref="panel" class="ik-popup t-template__panel" popover="manual">
      <ul v-show="open" :id="listId" class="t-template__list" role="listbox" aria-label="Tokens">
        <li
          v-for="(token, index) in offered"
          :id="`${listId}-${index}`"
          :key="token"
          class="ik-popup__option t-template__option"
          :class="{ 'ik-popup__option--active': index === active }"
          role="option"
          :aria-selected="index === active ? 'true' : 'false'"
          @mousedown.prevent
          @click="take(token)"
          >{{
            braced(token)
          }}</li
        >
      </ul>
    </div>
  </div>
</template>

<style>
.t-template {
  min-width: 0;
}
.t-template__panel {
  position: fixed;
  inset: auto;
  max-height: 240px;
  overflow-y: auto;
}
.t-template__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-template__option {
  font-family: var(--ik-font-mono);
  overflow-wrap: anywhere;
}
</style>
