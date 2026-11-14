<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import {
  ChevronForwardOutline,
  CreateOutline,
  EnterOutline,
  ListOutline,
  LocationOutline,
} from '@vicons/ionicons5'
import { ActionMenu, Button, Icon, PageHeader, Toggle, ToneChip } from '@inator/ui-kit/v2'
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
const emit = defineEmits<{ move: []; edit: []; menu: [key: string | number] }>()
// The page's edit mode: the cards' pencils, empty fields and empty cards show while it is on.
const edit = defineModel<boolean>('edit', { default: false })

const settings = useSettingsStore()
const menu = computed(() => thingMenu(props.thing, settings.canEdit()))
</script>

<template>
  <!-- No thumbnail here: the Photos card right below shows the photo. -->
  <PageHeader :title="thing.name" class="t-head">
    <template #meta>
      <div class="t-head__meta">
        <!-- The path is where it lives; a top-level Thing has none to show. -->
        <nav v-if="thing.path.length" class="t-head__path" aria-label="Where it lives">
          <Icon :size="14" class="t-head__pin"><LocationOutline /></Icon>
          <!-- Each chevron stays with the crumb before it, so a wrapped line never starts with one. -->
          <span v-for="(step, index) in thing.path" :key="step.id" class="t-head__step">
            <RouterLink :to="`/things/${step.id}`" class="t-head__crumb">{{
              step.name
            }}</RouterLink>
            <Icon v-if="index < thing.path.length - 1" :size="12" class="t-dim">
              <ChevronForwardOutline />
            </Icon>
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
          <!-- Last, so on a phone it wraps alone and the class chips stay up. -->
          <ContentsValueChip
            v-if="hasContentsValue(thing.contents_value)"
            :value="thing.contents_value"
            :name="thing.name"
          />
        </div>
        <nav v-if="lists.length" class="t-head__lists" aria-label="In lists">
          <Icon :size="14" class="t-head__pin"><ListOutline /></Icon>
          <span class="t-muted">In</span>
          <span v-for="(list, index) in lists" :key="list.id" class="t-head__step">
            <RouterLink :to="`/lists/${list.id}`" class="t-head__crumb">{{ list.name }}</RouterLink
            ><span v-if="index < lists.length - 1" class="t-dim">,</span>
          </span>
        </nav>
        <p v-if="thing.slot" class="t-head__slot">
          <span class="t-muted">Fills</span>
          <strong>{{ thing.slot.field_name }}</strong>
          <span class="t-muted">of its {{ thing.slot.class_name }}</span>
          <ToneChip v-if="thing.slot.off_class" tone="warning" compact>
            not a {{ orList(thing.slot.accepts_classes.map((cls) => cls.name)) }}
          </ToneChip>
        </p>
      </div>
    </template>
    <!-- On the title's line; under the name when they need more than its 45%. -->
    <template #actions>
      <div class="t-head__actions">
        <span class="t-head__mode">
          <span class="t-head__mode-label" @click="edit = !edit">Edit mode</span>
          <Toggle v-model="edit" aria-label="Edit mode" />
        </span>
        <!-- Icon buttons of the ⋮'s size and look beside it; the browser's own tooltip names them. -->
        <Button icon-only aria-label="Move to…" title="Move to…" @click="emit('move')">
          <template #icon><EnterOutline /></template>
        </Button>
        <Button icon-only aria-label="Edit" title="Edit" @click="emit('edit')">
          <template #icon><CreateOutline /></template>
        </Button>
        <ActionMenu :options="menu" aria-label="Thing actions" @select="emit('menu', $event)" />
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
.t-head__slot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 6px;
  margin: 0;
  font-size: var(--inator-font-body);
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
