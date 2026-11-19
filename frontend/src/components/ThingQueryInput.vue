<script setup lang="ts">
// The Things search: the kit's text input with the query coloured under its
// (transparent) text, suggestions for keys, classes, fields and values at
// the caret, a short syntax help, and the server's complaint about the query
// with the part it is about underlined. Suggestions and complaint share one
// panel over the page, as wide as the field, the complaint under the
// suggestions: neither moves anything around the field. Plain words type as in any
// search field: suggestions open only where a key or a class name could
// start (two letters in), and Enter, or Tab on a plain word, takes one only
// once the arrows have picked it.
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useId,
  useTemplateRef,
  watch,
} from 'vue'
import { Icon, InfoTip, TextInput, useAnchoredPopover } from '@inator/ui-kit/v2'
import {
  QUERY_MAX_LENGTH,
  type QueryProblem,
  type QuerySuggestion,
  type QueryVocabulary,
  highlightTokens,
  suggestions,
} from '../lib/thingQuery'

const props = withDefaults(
  defineProps<{
    vocabulary: QueryVocabulary
    problem?: QueryProblem | null
    placeholder?: string
    ariaLabel?: string
    // What the box may hold: less than a query may be when it is laid over a default search.
    maxLength?: number
  }>(),
  {
    problem: null,
    placeholder: 'Search things…',
    ariaLabel: 'Search things',
    maxLength: QUERY_MAX_LENGTH,
  },
)
const model = defineModel<string>({ default: '' })

const listId = useId()
const problemId = useId()
const field = useTemplateRef<HTMLElement>('field')
const mirror = useTemplateRef<HTMLElement>('mirror')
const panel = useTemplateRef<HTMLElement>('panel')
const list = useTemplateRef<HTMLElement>('list')
const caret = ref(0)
const focused = ref(false)
// Closed by Escape or a pick until the next keystroke.
const dismissed = ref(false)
// The pointer on the field or on the panel; a moment's grace on leaving, so
// it can cross the gap between them, as onto the kit's InfoTip.
const hovered = ref(false)
let leaving: ReturnType<typeof setTimeout> | undefined
function pointerIn() {
  clearTimeout(leaving)
  hovered.value = true
}
function pointerOut() {
  clearTimeout(leaving)
  leaving = setTimeout(() => {
    hovered.value = false
  }, 200)
}
// The complaint put away by Escape or a press elsewhere, until the field is
// come back to.
const problemDismissed = ref(false)
const active = ref(-1)
const scroll = ref(0)

function inputElement(): HTMLInputElement | null {
  return field.value?.querySelector('input') ?? null
}

interface Piece {
  text: string
  kind: string
  wrong: boolean
}

/** The query in coloured pieces, the part the server complains about marked. */
const pieces = computed<Piece[]>(() => {
  const text = model.value
  const cuts = new Set<number>([0, text.length])
  const tokens = highlightTokens(text)
  for (const token of tokens) {
    cuts.add(token.start)
    cuts.add(token.end)
  }
  const problem = props.problem
  if (problem) {
    cuts.add(Math.min(problem.start, text.length))
    cuts.add(Math.min(problem.end, text.length))
  }
  const sorted = [...cuts].sort((a, b) => a - b)
  const out: Piece[] = []
  for (let i = 0; i + 1 < sorted.length; i += 1) {
    const start = sorted[i] as number
    const end = sorted[i + 1] as number
    const token = tokens.find((item) => item.start <= start && end <= item.end)
    out.push({
      text: text.slice(start, end),
      kind: token?.kind ?? 'text',
      wrong: !!problem && start >= problem.start && end <= problem.end,
    })
  }
  return out
})

const offered = computed<QuerySuggestion[]>(() =>
  focused.value && !dismissed.value ? suggestions(model.value, caret.value, props.vocabulary) : [],
)
const open = computed(() => offered.value.length > 0)
// Like a tooltip: said while the field is in hand or under the pointer.
const saying = computed(
  () => !!props.problem && (focused.value || hovered.value) && !problemDismissed.value,
)
const shown = computed(() => open.value || saying.value)

// Escape puts the complaint away wherever focus is, as it closes an InfoTip;
// in the field its own keydown does that.
function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key !== 'Escape' || field.value?.contains(event.target as Node | null)) return
  problemDismissed.value = true
}
watch(saying, (now) => {
  if (now) document.addEventListener('keydown', onDocumentKeydown, true)
  else document.removeEventListener('keydown', onDocumentKeydown, true)
})

/** The input's own box, without the help beside it: what the panel lines up with. */
function control(): HTMLElement | null {
  return field.value?.querySelector<HTMLElement>('.ik-control') ?? null
}

const popover = useAnchoredPopover({
  anchor: control,
  popover: panel,
  align: 'start',
  minHeight: 80,
  onDismiss: () => {
    dismissed.value = true
    problemDismissed.value = true
  },
  inside: () => [field.value],
})

/** Edge to edge with the input, then under (or over) it. */
function placePanel() {
  const anchor = control()
  if (!panel.value || !anchor) return
  panel.value.style.width = `${anchor.getBoundingClientRect().width}px`
  fitRows()
  popover.place()
}

// One shape for the whole open list: where any row's key leaves its hint too
// little room beside it, every row puts its hint under its key; else every
// hint stays beside its key, cut short.
const stacked = ref(false)
function fitRows() {
  const rows = list.value
  if (!rows) return
  rows.classList.remove('t-query__list--stacked')
  const under = [...rows.querySelectorAll<HTMLElement>('.t-query__option')].some((row) => {
    const label = row.querySelector('.t-query__label')?.getBoundingClientRect()
    const detail = row.querySelector('.t-query__detail')?.getBoundingClientRect()
    return !!label && !!detail && detail.top >= label.bottom - 1
  })
  rows.classList.toggle('t-query__list--stacked', under)
  stacked.value = under
}

watch(open, () => {
  active.value = -1
})
watch(shown, async (now) => {
  await nextTick()
  if (now && panel.value && control()) {
    popover.show()
    placePanel()
  } else popover.hide()
})
watch([offered, () => props.problem], async () => {
  if (active.value >= offered.value.length) active.value = -1
  await nextTick()
  if (shown.value) placePanel()
})

function syncCaret() {
  const input = inputElement()
  if (!input) return
  caret.value = input.selectionStart ?? model.value.length
  scroll.value = input.scrollLeft
}

function onInput() {
  dismissed.value = false
  problemDismissed.value = false
  void nextTick(syncCaret)
}

async function take(suggestion: QuerySuggestion) {
  model.value = suggestion.text
  active.value = -1
  await nextTick()
  const input = inputElement()
  input?.focus()
  input?.setSelectionRange(suggestion.caret, suggestion.caret)
  syncCaret()
}

/** Whether the word at the caret is already a field or a key's value (`server.`, `class:`). */
function writingSyntax(): boolean {
  const before = model.value.slice(0, caret.value)
  const word = before.slice(before.search(/[^\s()]*$/u))
  return /[.:<>=]/u.test(word)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && shown.value) {
    dismissed.value = true
    problemDismissed.value = true
    event.preventDefault()
    event.stopPropagation()
    return
  }
  if (!open.value) {
    if (event.key === 'ArrowDown' && dismissed.value) {
      dismissed.value = false
      event.preventDefault()
    }
    return
  }
  const count = offered.value.length
  if (event.key === 'ArrowDown') {
    active.value = (active.value + 1) % count
    event.preventDefault()
  } else if (event.key === 'ArrowUp') {
    active.value = active.value <= 0 ? count - 1 : active.value - 1
    event.preventDefault()
  } else if (event.key === 'Enter' && active.value >= 0) {
    event.preventDefault()
    void take(offered.value[active.value] as QuerySuggestion)
  } else if (event.key === 'Tab' && !event.shiftKey && (active.value >= 0 || writingSyntax())) {
    // Tab leaves the field from a plain word; it completes a key's value or a field.
    event.preventDefault()
    void take(offered.value[Math.max(active.value, 0)] as QuerySuggestion)
  }
}

// The coloured copy sits exactly where the input draws its text.
let resize: ResizeObserver | undefined
function placed() {
  placeMirror()
  if (shown.value) placePanel()
}
function placeMirror() {
  const input = inputElement()
  const box = field.value
  const copy = mirror.value
  if (!input || !box || !copy) return
  const style = getComputedStyle(input)
  const inputBox = input.getBoundingClientRect()
  const fieldBox = box.getBoundingClientRect()
  // Measured on screen, laid out unscaled: a dialog still scaling in as the
  // field mounts (Settings → General) would otherwise shift the copy for good.
  // offsetWidth is whole pixels: within one of the box, nothing is scaled.
  const scale =
    box.offsetWidth && Math.abs(fieldBox.width - box.offsetWidth) >= 1
      ? fieldBox.width / box.offsetWidth
      : 1
  const left = Number.parseFloat(style.paddingLeft) + Number.parseFloat(style.borderLeftWidth)
  const right = Number.parseFloat(style.paddingRight) + Number.parseFloat(style.borderRightWidth)
  const width = inputBox.width / scale
  const height = inputBox.height / scale
  copy.style.left = `${(inputBox.left - fieldBox.left) / scale + left}px`
  copy.style.top = `${(inputBox.top - fieldBox.top) / scale}px`
  copy.style.width = `${Math.max(0, width - left - right)}px`
  copy.style.height = `${height}px`
  // The shorthand first: it sets a line height of its own.
  copy.style.font = style.font
  copy.style.lineHeight = `${height}px`
  copy.style.letterSpacing = style.letterSpacing
}

onMounted(() => {
  placeMirror()
  const input = inputElement()
  if (!input) return
  input.addEventListener('scroll', syncCaret)
  if (typeof ResizeObserver !== 'undefined') {
    resize = new ResizeObserver(placed)
    resize.observe(input)
  }
})
onBeforeUnmount(() => {
  clearTimeout(leaving)
  document.removeEventListener('keydown', onDocumentKeydown, true)
  resize?.disconnect()
  inputElement()?.removeEventListener('scroll', syncCaret)
})
watch(model, () => void nextTick(syncCaret))

function come() {
  focused.value = true
  problemDismissed.value = false
}

const activeId = computed(() => (active.value >= 0 ? `${listId}-${active.value}` : undefined))
</script>

<template>
  <div class="t-query">
    <div
      ref="field"
      class="t-query__field"
      :class="{ 't-query__field--wrong': !!problem }"
      @focusin="come"
      @focusout="focused = false"
      @mouseenter="pointerIn"
      @mouseleave="pointerOut"
    >
      <TextInput
        v-model="model"
        type="search"
        class="t-query__input"
        :placeholder="placeholder"
        :aria-label="ariaLabel"
        :maxlength="maxLength"
        clearable
        inputmode="search"
        autocomplete="off"
        enterkeyhint="search"
        spellcheck="false"
        role="combobox"
        aria-autocomplete="list"
        :aria-expanded="open ? 'true' : 'false'"
        :aria-controls="listId"
        :aria-activedescendant="activeId"
        :aria-invalid="problem ? 'true' : undefined"
        :aria-describedby="problem ? problemId : undefined"
        @input="onInput"
        @keydown="onKeydown"
        @click="syncCaret"
        @keyup="syncCaret"
        @select="syncCaret"
      >
        <template #prefix>
          <svg viewBox="0 0 16 16">
            <circle cx="7" cy="7" r="4.5" fill="none" stroke="currentColor" stroke-width="1.5" />
            <path
              d="M10.5 10.5L14 14"
              fill="none"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linecap="round"
            />
          </svg>
        </template>
      </TextInput>
      <div ref="mirror" class="t-query__mirror" aria-hidden="true" data-testid="query-mirror">
        <span class="t-query__line" :style="{ transform: `translateX(${-scroll}px)` }"
          ><span
            v-for="(piece, index) in pieces"
            :key="index"
            :class="[`t-q-${piece.kind}`, { 't-q-wrong': piece.wrong }]"
            >{{
              piece.text
            }}</span
          ></span
        >
      </div>
      <InfoTip class="t-query__help" :width="400" aria-label="Search syntax">
        <template #trigger><Icon name="help" /></template>
        <div class="t-query__syntax" data-testid="query-help">
          <p>Words find a name, maker, model, serial or field value. Space: all of them.</p>
          <dl>
            <dt>class:server</dt>
            <dd>of a class (also status: tag: place: list: name:)</dd>
            <dt>server.board:asus</dt>
            <dd>field has it; = is exactly</dd>
            <dt>gpu.vram&gt;=12</dt>
            <dd>numbers: &gt; &lt; &gt;= &lt;= = !=</dd>
            <dt>!server.board</dt>
            <dd>field or slot empty; server.gpu:* filled</dd>
            <dt>details.maker:AMD</dt>
            <dd>
              Details and Purchase fields, added ones too: details.x, purchase.x (both names are
              reserved)
            </dd>
            <dt>price&gt;1000</dt>
            <dd>
              also price:100..500, price&gt;1000eur (that currency only; plain: any),
              bought:2025-01..2025-06, warranty&lt;2026-01, added&gt;-7d, warranty&lt;+30d
            </dd>
            <dt>shop:aliexpress</dt>
            <dd> also link: notes: currency:eur asset:000-123 qty&gt;1 changed:2026-11; !shop </dd>
            <dt>status:any</dt>
            <dd>no filter on a key, any key (is:any, tag:any…); key:"any" is the word</dd>
            <dt>a OR b, ( )</dt>
            <dd>either; group with parentheses</dd>
            <dt>-tag:old</dt>
            <dd>leave out; "rack 2" in quotes</dd>
            <dt>sort:server.ram:desc</dt>
            <dd>
              order by a field or by name, added, bought, price, asset…; :desc largest first; more
              sort: break ties
            </dd>
          </dl>
        </div>
      </InfoTip>
    </div>
    <!-- Spoken as it comes; the panel shows it only while the field is in hand. -->
    <span class="t-query__spoken" aria-live="polite">{{ problem?.message ?? '' }}</span>
    <div
      ref="panel"
      class="ik-popup t-query__panel"
      popover="manual"
      data-testid="query-panel"
      @mouseenter="pointerIn"
      @mouseleave="pointerOut"
    >
      <ul
        v-show="open"
        :id="listId"
        ref="list"
        class="t-query__list"
        :class="{ 't-query__list--stacked': stacked }"
        role="listbox"
        :aria-label="`Suggestions for ${ariaLabel}`"
      >
        <li
          v-for="(item, index) in offered"
          :id="`${listId}-${index}`"
          :key="item.label"
          class="ik-popup__option t-query__option"
          :class="{ 'ik-popup__option--active': index === active }"
          role="option"
          :aria-selected="index === active ? 'true' : 'false'"
          @mousedown.prevent
          @click="take(item)"
        >
          <span class="t-query__label">{{ item.label }}</span>
          <span class="t-query__detail" :title="item.detail">{{ item.detail }}</span>
        </li>
      </ul>
      <p
        v-if="problem"
        v-show="saying"
        :id="problemId"
        class="t-query__problem"
        :class="{ 't-query__problem--under': open }"
        >{{
          problem.message
        }}</p
      >
    </div>
  </div>
</template>

<style>
.t-query {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.t-query__field {
  position: relative;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.t-query__input {
  flex: 1 1 auto;
  min-width: 0;
}

/* The input keeps its caret and selection; the coloured copy shows the text. */
.t-query__input .ik-control__input {
  color: transparent;
  caret-color: var(--color-text-strong);
}

.t-query__input .ik-control__input::selection {
  color: transparent;
  background: color-mix(in srgb, var(--color-brand) 35%, transparent);
}

.t-query__input .ik-control__input::-webkit-search-decoration,
.t-query__input .ik-control__input::-webkit-search-cancel-button {
  appearance: none;
}

.t-query__mirror {
  position: absolute;
  overflow: hidden;
  pointer-events: none;
  white-space: pre;
  color: var(--color-text-strong);
}

.t-query__line {
  display: inline-block;
}

.t-q-key {
  color: var(--color-info, var(--ik-tone-info-fallback));
}

.t-q-dot {
  color: var(--color-text-muted);
}

/* Colour only: a heavier or other face would move the text off the caret. */
.t-q-op,
.t-q-logic {
  color: var(--color-brand);
}

.t-q-value,
.t-q-phrase {
  color: var(--color-success, var(--ik-tone-success-fallback));
}

.t-q-error,
.t-q-wrong {
  color: var(--color-danger, var(--color-error, var(--ik-tone-danger-fallback)));
  text-decoration: underline wavy
    var(--color-danger, var(--color-error, var(--ik-tone-danger-fallback)));
  text-decoration-skip-ink: none;
  text-underline-offset: 3px;
}

.t-query__field--wrong .ik-control {
  border-color: var(--color-danger, var(--color-error, var(--ik-tone-danger-fallback)));
}

/* The help inside the field, at its right end: the control keeps that room
   (its padding), so the clear × stands before it and typed text never runs
   under it; the mirror follows the input's own box. */
.t-query__input.ik-control {
  padding-right: 36px;
}

/* The icon's own box, where it stood beside the field, centred in the last
   36px: the tip it opens starts no lower (a phone's screen holds the whole
   syntax with about a pixel to spare); a press lands on the 36px square
   around it. The kit's InfoTip has no press area larger than its icon yet,
   so it is set here on the trigger (ui-kit#292). */
.t-query__help {
  position: absolute;
  top: 11px;
  right: 11px;
  z-index: 1;
  color: var(--color-text-muted);
}

.t-query__help .ik-info-tip__trigger {
  position: relative;
}

.t-query__help .ik-info-tip__trigger::before {
  content: '';
  position: absolute;
  top: 50%;
  left: 50%;
  width: 36px;
  height: 36px;
  transform: translate(-50%, -50%);
}

@media (hover: hover) and (pointer: fine) {
  .t-query__help .ik-info-tip__trigger:hover {
    color: var(--color-text-strong);
  }
}

.t-query__syntax p {
  margin: 0 0 6px;
}

.t-query__syntax dl {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 3px 8px;
  margin: 0;
}

.t-query__syntax dt {
  font-family: var(--font-mono, ui-monospace, monospace);
  color: var(--color-text-strong);
  white-space: nowrap;
}

.t-query__syntax dd {
  margin: 0;
}

.t-query__spoken {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

/* Over the page, not in it: nothing around the field moves as it opens. The
   suggestions scroll on their own; the complaint stays in sight under them. */
.t-query__panel {
  position: fixed;
  inset: auto;
  flex-direction: column;
  max-height: 320px;
  overflow: hidden;
}

.t-query__panel:popover-open {
  display: flex;
}

.t-query__list {
  flex: 0 1 auto;
  min-height: 0;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  list-style: none;
}

.t-query__problem {
  flex: none;
  margin: 0;
  padding: 6px 10px;
  color: var(--color-danger, var(--color-error, var(--ik-tone-danger-fallback)));
  font-size: 12.5px;
  line-height: 16px;
}

.t-query__problem--under {
  margin-top: 6px;
  border-top: 1px solid var(--color-border);
  padding-top: 10px;
}

.t-query__option {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: 12px;
  min-width: 0;
  cursor: pointer;
}

/* What a suggestion writes is never cut: it takes its whole width, breaking
   only a name longer than the panel. The hint has the rest, cut short (its
   whole text is its title); with too little room it goes under the key, and
   then so does every row's (fitRows). */
.t-query__label {
  flex: 0 1 auto;
  max-width: 100%;
  font-family: var(--font-mono, ui-monospace, monospace);
  overflow-wrap: anywhere;
}

.t-query__detail {
  flex: 1 1 6rem;
  min-width: 6rem;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12.5px;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.t-query__list--stacked .t-query__detail {
  flex-basis: 100%;
  text-align: left;
}
</style>
