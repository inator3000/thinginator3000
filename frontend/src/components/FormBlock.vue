<script setup lang="ts">
import { nextTick, useTemplateRef, watch } from 'vue'
import { CloseOutline } from '@vicons/ionicons5'
import { PageCard, SectionHeader, SoftButton, CardAction } from '@inator/ui-kit'

// One class of the Thing form, a card like the Thing page's: its title on a
// header band with the block's own actions and an × to take it off the
// Thing, then its fields. Taken off
// it folds to one line as tall as that band, saying what Save will clear,
// with an Undo; nothing is sent until Save.
const props = defineProps<{
  title: string
  /** Folded: Save removes it. */
  removed: boolean
  /** What the folded line says after the title, e.g. "4 values cleared". */
  cleared?: string
  /** Every Thing has it: no ×. */
  fixed?: boolean
}>()
const emit = defineEmits<{ remove: []; undo: [] }>()

// The pressed control goes away: focus moves to the one taking its place.
const strip = useTemplateRef<HTMLElement>('strip')
const card = useTemplateRef<InstanceType<typeof PageCard>>('card')
watch(
  () => props.removed,
  async (removed, before) => {
    if (removed === before) return
    await nextTick()
    const root = removed ? strip.value : (card.value?.$el as HTMLElement | undefined)
    root
      ?.querySelector<HTMLElement>(removed ? 'button' : '.t-block__remove button, button')
      ?.focus()
  },
)
</script>

<template>
  <PageCard v-if="removed" flush>
    <div ref="strip" class="t-block__strip" role="status">
      <span class="t-block__strip-text">
        <strong>{{ title }}</strong>
        will be removed<template v-if="cleared"> · {{ cleared }}</template>
      </span>
      <SoftButton size="tiny" variant="quiet" class="t-block__undo" @click="emit('undo')"
        >Undo</SoftButton
      >
    </div>
  </PageCard>
  <PageCard v-else ref="card" flush>
    <SectionHeader :title="title" size="sm" :flush="false" class="t-block__head">
      <template v-if="!fixed || $slots.actions" #actions>
        <slot name="actions" />
        <span v-if="!fixed" class="t-block__remove">
          <CardAction label="Remove from this thing" :icon="CloseOutline" @click="emit('remove')" />
        </span>
      </template>
    </SectionHeader>
    <div class="t-block__body">
      <slot />
    </div>
  </PageCard>
</template>

<style scoped>
/* The kit's card header (a flush card's non-flush SectionHeader), closer to
   the card's top edge and set apart from the fields: a raised band over the
   card's width with the card's own border under it. The folded strip has the
   band's height and inset: its card ends where a block's band does. The band
   is the × (29px) and 8px above and below it; a block without one keeps it. */
.t-block__head.inator-section-header,
.t-block__strip {
  --t-block-band: 45px;
  padding: 8px var(--inator-page-card-padding, 20px);
}
.t-block__head.inator-section-header {
  min-height: calc(var(--t-block-band) + 1px);
  border-bottom-color: var(--color-border);
  background: var(--color-surface-2);
}
.t-block__body {
  padding: var(--inator-page-card-content-gap, 14px) var(--inator-page-card-padding, 20px)
    var(--inator-page-card-padding, 20px);
}
.t-block__strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: var(--t-block-band);
}
.t-block__strip-text {
  min-width: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-block__strip-text strong {
  color: var(--color-text-strong);
  font-weight: 600;
}
/* The text wraps on a phone; the button keeps its word. */
.t-block__undo {
  flex: none;
}
.t-block__remove {
  display: inline-flex;
}
</style>
