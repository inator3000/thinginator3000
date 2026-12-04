<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  ActionMenu,
  Button,
  Icon,
  IK_MOBILE_BREAKPOINT,
  icons,
  PageHeader,
  ScrollRow,
  Toggle,
  ToneChip,
  useMediaQuery,
} from '@inator/ui-kit/v2'
import type { Thing, ThingListRef } from '../api/contracts'
import { hasContentsValue } from '../lib/contentsValue'
import { pathText, STATUS_LABELS, STATUS_TONES } from '../lib/things'
import { orList } from '../lib/classes'
import { thingMenu } from '../lib/thingSpecs'
import { useSettingsStore } from '../stores/settings'
import AssetIdChip from './AssetIdChip.vue'
import ContentsValueChip from './ContentsValueChip.vue'

// The Thing page's header: name, where it lives, its chips (among them the
// static lists it is in, `lists`), and the actions. Maker and model stay in Details.
// `csvBusy`: the page's Export inside as CSV is being made.
const props = withDefaults(
  defineProps<{ thing: Thing; lists?: readonly ThingListRef[]; csvBusy?: boolean }>(),
  { lists: () => [], csvBusy: false },
)
const emit = defineEmits<{
  move: []
  edit: []
  menu: [key: string | number]
  /** "not a SSD" pressed: make it one of the classes its slot asks for. */
  fixClass: [classes: NonNullable<Thing['slot']>['accepts_classes']]
}>()
// The page's edit mode: the cards' pencils, empty fields and empty cards show while it is on.
const edit = defineModel<boolean>('edit', { default: false })

// A viewer of the workspace gets the page to read: no switch, no Move, no
// Edit, and a ⋮ only with what is left for them.
const settings = useSettingsStore()
const canEdit = settings.canEdit()
// On a phone Move and Edit leave the title's row for the ⋮ (Move is in it
// already), so the switch beside it is the only other control there.
const phone = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)
const menu = computed(() => {
  const items = thingMenu(props.thing, canEdit, props.csvBusy)
  return phone.value && canEdit ? [{ key: 'edit', label: 'Edit' }, ...items] : items
})
function select(key: string | number) {
  if (key === 'edit') emit('edit')
  else emit('menu', key)
}
// The Thing whose slot it fills is its parent: linked while it is on its path.
const slotParent = computed(() =>
  props.thing.slot && props.thing.parent_id
    ? (props.thing.path.find((step) => step.id === props.thing.parent_id) ?? null)
    : null,
)
const offClassText = computed(() =>
  props.thing.slot
    ? `not a ${orList(props.thing.slot.accepts_classes.map((cls) => cls.name))}`
    : '',
)
// What a press on the chip does: one class is added at once; several, a choice first.
const fixText = computed(() => {
  const accepts = props.thing.slot?.accepts_classes ?? []
  return accepts.length === 1 ? `Add ${accepts[0]!.name}` : 'Pick a class to add'
})

// Where it lives, on one line: the first place says which part of the home,
// the nearest one is the answer to "where is it". When the crumbs do not fit,
// the places between them fold into one "…", the one nearest the Thing first
// ("Home › First floor › … › Network cabinet"); only then is the first place
// cut, and the nearest one last. The "…" is a button that names the places it
// holds and opens the whole path, wrapping as it needs, until the next Thing.
const first = computed(() => (props.thing.path.length > 1 ? props.thing.path[0] : undefined))
const nearest = computed(() => props.thing.path.at(-1))
const middle = computed(() => props.thing.path.slice(1, -1))
const folded = ref(0)
const pathOpen = ref(false)
const shownMiddle = computed(() =>
  pathOpen.value ? middle.value : middle.value.slice(0, middle.value.length - folded.value),
)
const foldedNames = computed(() =>
  middle.value.slice(middle.value.length - folded.value).map((step) => step.name),
)
const pathLine = ref<HTMLElement>()
const cut = (box: Element | null | undefined) => !!box && box.scrollWidth > box.clientWidth + 0.5
/** Folds as far as the line needs; `afresh` unfolds first (a wider line, a font). */
async function fold(afresh: boolean) {
  const line = pathLine.value
  if (!line || pathOpen.value) return
  if (afresh && folded.value) {
    folded.value = 0
    await nextTick()
  }
  const names = () => [...line.querySelectorAll('.t-head__name')]
  while ((cut(line) || names().some(cut)) && folded.value < middle.value.length) {
    folded.value += 1
    await nextTick()
  }
}
// Opening the path removes the "…" (a one-way reveal, not a disclosure):
// focus moves on to the first place it held, so a keyboard or a screen
// reader carries on in the path rather than at the top of the page.
async function openPath() {
  const shown = shownMiddle.value.length
  pathOpen.value = true
  await nextTick()
  const links = pathLine.value?.querySelectorAll<HTMLElement>('.t-head__step--middle a')
  links?.[shown]?.focus()
}
let observer: ResizeObserver | undefined
let lineWidth = 0
const fonts = typeof document === 'undefined' ? undefined : document.fonts
const refit = () => void fold(true)
function watchLine(line: HTMLElement | undefined) {
  observer?.disconnect()
  lineWidth = 0
  if (!line || typeof ResizeObserver === 'undefined') return
  observer = new ResizeObserver(() => {
    const grew = line.clientWidth > lineWidth
    lineWidth = line.clientWidth
    void fold(grew)
  })
  observer.observe(line)
}
watch(pathLine, watchLine)
onMounted(() => {
  fonts?.addEventListener('loadingdone', refit)
  void fold(false)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  fonts?.removeEventListener('loadingdone', refit)
})
watch(
  () => props.thing.path.map((step) => step.id).join('/'),
  () => {
    folded.value = 0
    pathOpen.value = false
    void nextTick(() => fold(false))
  },
)
</script>

<template>
  <!-- No thumbnail here: the Photos card right below shows the photo. -->
  <PageHeader :title="thing.name" actions-placement="corner" class="t-head">
    <template #meta>
      <div class="t-head__meta">
        <!-- The path is where it lives; a top-level Thing has none to show. -->
        <nav
          v-if="nearest"
          ref="pathLine"
          class="t-head__path"
          :class="{ 't-head__path--open': pathOpen }"
          aria-label="Where it lives"
          :title="pathText(thing.path)"
        >
          <Icon name="storage" :size="14" class="t-head__pin" />
          <!-- Each chevron stays with the crumb before it, so an open path that
               wraps never starts a line with one. -->
          <span v-if="first" class="t-head__step t-head__step--first">
            <RouterLink :to="`/things/${first.id}`" class="t-head__crumb"
              ><span class="t-head__name">{{ first.name }}</span></RouterLink
            >
            <Icon name="forward" :size="12" class="t-dim" />
          </span>
          <span
            v-for="step in shownMiddle"
            :key="step.id"
            class="t-head__step t-head__step--middle"
          >
            <RouterLink :to="`/things/${step.id}`" class="t-head__crumb"
              ><span class="t-head__name">{{ step.name }}</span></RouterLink
            >
            <Icon name="forward" :size="12" class="t-dim" />
          </span>
          <span class="t-head__tail">
            <span v-if="folded && !pathOpen" class="t-head__step t-head__step--fold">
              <button
                type="button"
                class="t-head__crumb t-head__fold"
                :aria-label="`Show the places between: ${foldedNames.join(' › ')}`"
                :title="pathText(thing.path)"
                @click="openPath"
              >
                …
              </button>
              <Icon name="forward" :size="12" class="t-dim" />
            </span>
            <span class="t-head__step t-head__step--last">
              <RouterLink :to="`/things/${nearest.id}`" class="t-head__crumb"
                ><span class="t-head__name">{{ nearest.name }}</span></RouterLink
              >
            </span>
          </span>
        </nav>
        <!-- One row: what does not fit scrolls sideways, in this order. -->
        <ScrollRow class="t-head__chips" label="About this Thing">
          <AssetIdChip v-if="thing.asset_label" :label="thing.asset_label" />
          <ToneChip :tone="STATUS_TONES[thing.status]" dot compact>{{
            STATUS_LABELS[thing.status]
          }}</ToneChip>
          <ToneChip v-if="thing.is_place" tone="brand" compact>Place</ToneChip>
          <ToneChip v-for="cls in thing.classes" :key="cls.id" tone="brand" compact>{{
            cls.name
          }}</ToneChip>
          <!-- The static lists it is in, each a chip to its list's page. -->
          <RouterLink
            v-for="list in lists"
            :key="list.id"
            :to="`/lists/${list.id}`"
            class="t-head__list"
            :aria-label="`In list ${list.name}`"
            :title="`In list ${list.name}`"
          >
            <ToneChip compact>
              <template #leading><Icon name="lists" :size="12" /></template>
              {{ list.name }}
            </ToneChip>
          </RouterLink>
          <!-- In a slot of the Thing it is inside: which one, among its chips. -->
          <!-- A link to the Thing it is installed in, while that one is on its path.
               Its name starts with the text it shows (WCAG 2.5.3). -->
          <RouterLink
            v-if="thing.slot && slotParent"
            :to="`/things/${slotParent.id}`"
            class="t-head__list t-head__in"
            :aria-label="`Fills ${thing.slot.field_name} of its ${thing.slot.class_name}, in ${slotParent.name}`"
            :title="`In ${slotParent.name}`"
          >
            <ToneChip compact class="t-head__slot"
              >Fills {{ thing.slot.field_name }} of its {{ thing.slot.class_name }}</ToneChip
            >
          </RouterLink>
          <ToneChip v-else-if="thing.slot" compact class="t-head__slot"
            >Fills {{ thing.slot.field_name }} of its {{ thing.slot.class_name }}</ToneChip
          >
          <!-- Not of the class the slot asks for: said as a chip. For an editor
               the chip is the control: a press adds the class (a choice first
               when the slot takes several); its tooltip says which. -->
          <template v-if="thing.slot?.off_class">
            <button
              v-if="canEdit"
              type="button"
              class="t-head__off"
              :title="fixText"
              :aria-label="`${offClassText}: ${fixText}`"
              @click="emit('fixClass', thing.slot.accepts_classes)"
            >
              <ToneChip tone="warning" compact>{{ offClassText }}</ToneChip>
            </button>
            <ToneChip v-else tone="warning" compact>{{ offClassText }}</ToneChip>
          </template>
          <!-- Last: on a phone the row scrolls to it after the class chips. -->
          <ContentsValueChip
            v-if="hasContentsValue(thing.contents_value)"
            :value="thing.contents_value"
            :name="thing.name"
          />
        </ScrollRow>
      </div>
    </template>
    <!-- In the corner at every width, on the title's first line only: the rest
         of the name, the path and the chips run under them across the whole
         width, where a phone's column beside them once squeezed and wrapped both. -->
    <template #actions>
      <div class="t-head__actions">
        <template v-if="canEdit">
          <!-- The switch's label: "Edit mode", on a phone a glyph that is not
               the Edit pencil (the switch's own name stays "Edit mode"). -->
          <span class="t-head__mode">
            <span class="t-head__mode-label" @click="edit = !edit"
              ><Icon name="editMode" :size="16" class="t-head__mode-glyph" />
              <span class="t-head__mode-text">Edit mode</span></span
            >
            <Toggle v-model="edit" aria-label="Edit mode" />
          </span>
          <!-- Icon buttons of the ⋮'s size and look beside it; the browser's own tooltip names them. -->
          <Button
            v-if="!phone"
            icon-only
            aria-label="Move to"
            title="Move to"
            @click="emit('move')"
          >
            <template #icon><icons.move /></template>
          </Button>
          <!-- The pencil's strokes run corner to corner of its box, where the
               folder and the dots leave a margin: drawn a size down, it looks
               the size of its neighbours. -->
          <Button v-if="!phone" icon-only aria-label="Edit" title="Edit" @click="emit('edit')">
            <template #icon><Icon name="edit" :size="14" /></template>
          </Button>
        </template>
        <ActionMenu
          v-if="menu.length"
          :options="menu"
          aria-label="Thing actions"
          @select="select"
        />
      </div>
    </template>
  </PageHeader>
</template>

<style scoped>
.t-head__meta {
  display: grid;
  flex-basis: 100%;
  gap: 6px;
  min-width: 0;
}
/* One quiet line under the title: normal-case muted text, on one line (the
   places between fold into "…"); opened, it wraps between crumbs. */
.t-head__path {
  display: flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: 2px 5px;
  min-width: 0;
  color: var(--color-text-muted);
  font-size: var(--inator-font-body);
  line-height: 1.35;
  white-space: nowrap;
}
.t-head__pin {
  flex: none;
  margin-right: 1px;
}
.t-head__step,
.t-head__tail {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}
/* The places between and the "…" stay whole: shown or folded, never cut. */
.t-head__step--middle,
.t-head__step--fold {
  flex: none;
}
/* The first place gives way first, down to a letter and its "…"; the nearest
   one, with the "…" before it, keeps its width while the first can, and a
   name longer than the line ends in its own ellipsis. */
.t-head__step--first {
  flex: 0 1000 auto;
  min-width: calc(1.6em + 17px);
}
.t-head__tail,
.t-head__step--last {
  flex: 0 1 auto;
}
.t-head__crumb {
  position: relative;
  display: inline-flex;
  min-width: 0;
  color: inherit;
  text-decoration: none;
}
.t-head__name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
/* A crumb is text in a line; its tap area reaches 32 px tall without spacing
   the line out (drawn by the link, so a cut name does not clip it). */
.t-head__crumb::after {
  content: '';
  position: absolute;
  inset: -7px -2px;
}
.t-head__crumb:hover {
  color: var(--color-brand);
}
/* The "…": a crumb that is a button, its tap area as wide as a finger. */
.t-head__fold {
  padding: 0 2px;
  border: 0;
  border-radius: 4px;
  background: none;
  font: inherit;
  line-height: inherit;
  cursor: pointer;
}
.t-head__fold::after {
  inset: -7px -8px;
}
.t-head__fold:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 1px;
}
/* Opened: every place, whole, the line wrapping between crumbs. */
.t-head__path--open {
  flex-wrap: wrap;
  white-space: normal;
}
.t-head__path--open .t-head__step {
  flex: 0 1 auto;
}
.t-head__path--open .t-head__tail {
  display: contents;
}
.t-head__path--open .t-head__name {
  overflow: visible;
  overflow-wrap: anywhere;
}
/* A list chip is a link: a long name is cut inside the chip (the title has it
   whole), a mouse's hover lights it up as a tag's chip in the Notes card
   (no ring: that is the keyboard's focus), and its tap area reaches 26 px
   tall without spacing the row out: 2px up and 4px down, as the Asset ID
   chip's, so it leaves the crumbs above their own. Its 1px margins make any
   line holding it as tall as the Asset ID chip (22px): a 20px line would put
   it 1px nearer the crumbs, where both press areas cannot fit. The kit has
   no link chip yet (ui-kit #286): the link wraps the kit's label chip and
   styles only itself. */
.t-head__list {
  position: relative;
  display: inline-flex;
  margin-block: 1px;
  max-width: min(220px, 100%);
  min-width: 0;
  border-radius: 999px;
  text-decoration: none;
}
.t-head__list::after {
  content: '';
  position: absolute;
  inset: -2px 0 -4px;
}
.t-head__list .ik-chip,
.t-head__off .ik-chip {
  transition: filter 0.15s ease;
}
@media (hover: hover) and (pointer: fine) {
  .t-head__list:hover .ik-chip,
  .t-head__off:hover .ik-chip {
    filter: brightness(1.25);
  }
}
.t-head__list:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
/* The slot chip as a link keeps its whole width, as it had as a plain chip:
   the row scrolls to it rather than cutting it short. */
.t-head__in {
  max-width: none;
}
/* The "not a …" chip as a button for an editor: the kit's warning chip, lit
   up under a mouse as the list chips, a ring for the keyboard, and a tap area
   26 px tall without spacing the row out (as the list chips). The kit has no
   chip that is a control yet (ui-kit #286). */
.t-head__off {
  position: relative;
  display: inline-flex;
  margin: 1px 0;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: none;
  font: inherit;
  cursor: pointer;
}
.t-head__off::after {
  content: '';
  position: absolute;
  inset: -2px 0 -4px;
}
.t-head__off:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
.t-head__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
/* The switch and its label, quieter than the buttons beside it. */
.t-head__mode {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-right: 4px;
}
.t-head__mode-label {
  color: var(--color-text-muted);
  font-size: 13px;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
}
.t-head__mode-label {
  display: flex;
  align-items: center;
}
/* On a phone the actions share the title's row: a glyph says what the
   switch is, where the words would take the title's room. */
.t-head__mode-glyph {
  display: none;
}
@media (max-width: 767px) {
  .t-head__mode-text {
    display: none;
  }
  .t-head__mode-glyph {
    display: inline-flex;
  }
}
</style>
