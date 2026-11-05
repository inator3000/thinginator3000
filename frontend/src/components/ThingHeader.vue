<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { NIcon } from 'naive-ui'
import {
  ChevronForwardOutline,
  CreateOutline,
  EnterOutline,
  LocationOutline,
} from '@vicons/ionicons5'
import {
  ActionMenu,
  CardAction,
  CopyButton,
  INATOR_MOBILE_BREAKPOINT,
  PageHeader,
  ToneChip,
  useMediaQuery,
} from '@inator/ui-kit'
import { Toggle } from '@inator/ui-kit/v2'
import type { Thing } from '../api/contracts'
import { hasContentsValue } from '../lib/contentsValue'
import { STATUS_LABELS, STATUS_TONES } from '../lib/things'
import { thingMenu } from '../lib/thingSpecs'
import { useSettingsStore } from '../stores/settings'
import ContentsValueChip from './ContentsValueChip.vue'

// The Thing page's header: name, where it lives, its chips, and the actions.
// Maker and model stay in Details.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ move: []; edit: []; menu: [key: string | number] }>()
// The page's edit mode: the cards' pencils, empty fields and empty cards show while it is on.
const edit = defineModel<boolean>('edit', { default: false })

const isPhone = useMediaQuery(`(max-width: ${INATOR_MOBILE_BREAKPOINT}px)`)
const actionsSlot = computed(() => (isPhone.value ? 'mobile-actions' : 'actions'))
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
          <n-icon :size="14" class="t-head__pin"><LocationOutline /></n-icon>
          <!-- Each chevron stays with the crumb before it, so a wrapped line never starts with one. -->
          <span v-for="(step, index) in thing.path" :key="step.id" class="t-head__step">
            <RouterLink :to="`/things/${step.id}`" class="t-head__crumb">{{
              step.name
            }}</RouterLink>
            <n-icon v-if="index < thing.path.length - 1" :size="12" class="t-dim">
              <ChevronForwardOutline />
            </n-icon>
          </span>
        </nav>
        <div class="t-head__chips">
          <CopyButton
            v-if="thing.asset_label"
            :value="thing.asset_label"
            label="Asset ID"
            mono
            size="tiny"
            class="t-head__asset"
          />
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
        <p v-if="thing.slot" class="t-head__slot">
          <span class="t-muted">Fills</span>
          <strong>{{ thing.slot.field_name }}</strong>
          <span class="t-muted">of its {{ thing.slot.class_name }}</span>
          <ToneChip v-if="thing.slot.off_class && thing.slot.accepts_class" tone="warning" compact>
            not a {{ thing.slot.accepts_class.name }}
          </ToneChip>
        </p>
      </div>
    </template>
    <!-- On a phone the kit puts these on the title's row; rendered once, in one slot. -->
    <template #[actionsSlot]>
      <div class="t-head__actions">
        <span class="t-head__mode">
          <span class="t-head__mode-label" @click="edit = !edit">Edit mode</span>
          <Toggle v-model="edit" aria-label="Edit mode" />
        </span>
        <CardAction page label="Move to…" :icon="EnterOutline" @click="emit('move')" />
        <CardAction page label="Edit" :icon="CreateOutline" @click="emit('edit')" />
        <ActionMenu :options="menu" aria-label="Thing actions" @select="emit('menu', $event)" />
      </div>
    </template>
  </PageHeader>
</template>

<style scoped>
/* The actions stay on the title's row: PageHeader centres them on its whole copy
   block, which here runs up to four lines (kit gap, ui-kit #113). */
@media (min-width: 768px) {
  .t-head.ak-page-header {
    align-items: flex-start;
  }
}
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
  gap: 6px;
}
/* The label's number as a chip; a tap copies it. */
.t-head__asset {
  height: 22px;
  padding: 0 8px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  font-size: 12px;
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
