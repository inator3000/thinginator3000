<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { ActionMenu, Button, Icon, icons, PageHeader, Toggle, ToneChip } from '@inator/ui-kit/v2'
import type { Thing, ThingListRef } from '../api/contracts'
import { hasContentsValue } from '../lib/contentsValue'
import { STATUS_LABELS, STATUS_TONES } from '../lib/things'
import { orList } from '../lib/classes'
import { thingMenu } from '../lib/thingSpecs'
import { useSettingsStore } from '../stores/settings'
import AssetIdChip from './AssetIdChip.vue'
import ContentsValueChip from './ContentsValueChip.vue'

// The Thing page's header: name, where it lives, its chips, the static
// lists it is in (`lists`), and the actions. Maker and model stay in Details.
const props = withDefaults(defineProps<{ thing: Thing; lists?: readonly ThingListRef[] }>(), {
  lists: () => [],
})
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
const menu = computed(() => thingMenu(props.thing, canEdit, edit.value))
const offClassText = computed(() =>
  props.thing.slot
    ? `not a ${orList(props.thing.slot.accepts_classes.map((cls) => cls.name))}`
    : '',
)
</script>

<template>
  <!-- No thumbnail here: the Photos card right below shows the photo. -->
  <PageHeader :title="thing.name" class="t-head">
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
          <!-- In a slot of the Thing it is inside: which one, among its chips. -->
          <ToneChip v-if="thing.slot" compact class="t-head__slot"
            >Fills {{ thing.slot.field_name }} of its {{ thing.slot.class_name }}</ToneChip
          >
          <!-- Not of the class the slot asks for: an editor makes it one from here. -->
          <template v-if="thing.slot?.off_class">
            <button
              v-if="canEdit"
              type="button"
              class="t-head__fix"
              :title="`Add ${orList(thing.slot.accepts_classes.map((cls) => cls.name))} to ${thing.name}`"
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
        <nav v-if="lists.length" class="t-head__lists" aria-label="In lists">
          <Icon name="lists" :size="14" class="t-head__pin" />
          <span class="t-muted">In</span>
          <span v-for="(list, index) in lists" :key="list.id" class="t-head__step">
            <RouterLink :to="`/lists/${list.id}`" class="t-head__crumb">{{ list.name }}</RouterLink
            ><span v-if="index < lists.length - 1" class="t-dim">,</span>
          </span>
        </nav>
      </div>
    </template>
    <!-- On the title's line; under the name when they need more than its 45%. -->
    <template #actions>
      <div class="t-head__actions">
        <template v-if="canEdit">
          <span class="t-head__mode">
            <span class="t-head__mode-label" @click="edit = !edit">Edit mode</span>
            <Toggle v-model="edit" aria-label="Edit mode" />
          </span>
          <!-- Icon buttons of the ⋮'s size and look beside it; the browser's own tooltip names them. -->
          <Button icon-only aria-label="Move to" title="Move to" @click="emit('move')">
            <template #icon><icons.move /></template>
          </Button>
          <!-- The pencil's strokes run corner to corner of its box, where the
               arrows and the dots leave a margin: drawn a size down, it looks
               the size of its neighbours. -->
          <Button icon-only aria-label="Edit" title="Edit" @click="emit('edit')">
            <template #icon><Icon name="edit" :size="14" /></template>
          </Button>
        </template>
        <ActionMenu
          v-if="menu.length"
          :options="menu"
          aria-label="Thing actions"
          @select="emit('menu', $event)"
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
.t-head__path,
.t-head__lists {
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
  gap: 6px;
}
/* "not a SSD" as a button: the chip as it is, pressable. */
.t-head__fix {
  display: inline-flex;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: none;
  font: inherit;
  cursor: pointer;
}
.t-head__fix:hover {
  filter: brightness(1.15);
}
.t-head__fix:active {
  filter: brightness(0.9);
}
.t-head__fix:focus-visible {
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
/* On a phone the actions share the title's row: the switch alone. */
@media (max-width: 767px) {
  .t-head__mode-label {
    display: none;
  }
}
</style>
