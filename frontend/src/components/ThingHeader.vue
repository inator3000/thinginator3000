<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import {
  ActionMenu,
  Button,
  Icon,
  IK_MOBILE_BREAKPOINT,
  icons,
  PageHeader,
  Toggle,
  ToneChip,
  useMediaQuery,
} from '@inator/ui-kit/v2'
import type { Thing, ThingListRef } from '../api/contracts'
import { hasContentsValue } from '../lib/contentsValue'
import { STATUS_LABELS, STATUS_TONES } from '../lib/things'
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
</script>

<template>
  <!-- No thumbnail here: the Photos card right below shows the photo. -->
  <PageHeader :title="thing.name" actions-placement="corner" class="t-head">
    <template #meta>
      <div class="t-head__meta">
        <!-- The path is where it lives; a top-level Thing has none to show. -->
        <nav v-if="thing.path.length" class="t-head__path" aria-label="Where it lives">
          <Icon name="storage" :size="14" class="t-head__pin" />
          <!-- Each chevron stays with the crumb before it, so a wrapped line never starts with one. -->
          <span v-for="(step, index) in thing.path" :key="step.id" class="t-head__step">
            <RouterLink :to="`/things/${step.id}`" class="t-head__crumb">{{
              step.name
            }}</RouterLink>
            <Icon name="forward" v-if="index < thing.path.length - 1" :size="12" class="t-dim" />
          </span>
        </nav>
        <div class="t-head__chips">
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
          <!-- Last, so on a phone it wraps alone and the class chips stay up. -->
          <ContentsValueChip
            v-if="hasContentsValue(thing.contents_value)"
            :value="thing.contents_value"
            :name="thing.name"
          />
        </div>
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
/* One quiet line under the title: normal-case muted text, wraps between crumbs. */
.t-head__path {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 5px;
  min-width: 0;
  color: var(--color-text-muted);
  font-size: var(--inator-font-body);
  line-height: 1.35;
}
.t-head__pin {
  margin-right: 1px;
}
.t-head__step {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}
.t-head__crumb {
  position: relative;
  color: inherit;
  text-decoration: none;
  overflow-wrap: anywhere;
}
/* A crumb is text in a wrapping line; its tap area reaches 32 px tall without
   spacing the line out. */
.t-head__crumb::after {
  content: '';
  position: absolute;
  inset: -7px -2px;
}
.t-head__crumb:hover {
  color: var(--color-brand);
}
.t-head__chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  min-width: 0;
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
   the row wraps it rather than cutting it short. */
.t-head__in {
  max-width: 100%;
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
