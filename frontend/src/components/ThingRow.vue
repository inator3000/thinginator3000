<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import { ChevronForwardOutline } from '@vicons/ionicons5'
import { ToneChip } from '@inator/ui-kit'
import { Row } from '@inator/ui-kit/v2'
import type { ThingSummary } from '../api/contracts'
import { insideText, STATUS_LABELS, thingSubtitle } from '../lib/things'
import ThingAvatar from './ThingAvatar.vue'
import ThingPath from './ThingPath.vue'

const props = withDefaults(
  defineProps<{
    thing: ThingSummary
    last?: boolean
    /** The second line: what it is, or where it lives. */
    meta?: 'sub' | 'path'
    /** A warning chip on the second line ("not a Memory module"). */
    flag?: string
    /** At the right edge, in place of how many are inside: what the list is sorted by. */
    figure?: string
    /** Nesting depth under a heading row (a slot's things under the slot). */
    indent?: number
  }>(),
  { last: false, meta: 'sub', flag: '', figure: '', indent: 0 },
)
const router = useRouter()
const away = computed(() => props.thing.status !== 'owned')
const sub = computed(() => thingSubtitle(props.thing))
// The path when asked for, or when there is nothing else to say.
const showsPath = computed(
  () => props.thing.path.length > 0 && (props.meta === 'path' || !sub.value),
)
const metaText = computed(() => (showsPath.value ? '' : sub.value))
</script>

<template>
  <Row class="t-thing-row" :indent="indent" @activate="router.push(`/things/${thing.id}`)">
    <template #leading>
      <ThingAvatar
        :name="thing.name"
        :place="thing.is_place"
        :cover="thing.cover"
        :dim="away"
        class="t-row__thumb"
      />
    </template>
    <span class="t-line" :class="away ? 't-muted' : 't-strong'">{{ thing.name }}</span>
    <span v-if="away || showsPath || metaText || flag || thing.asset_label" class="t-meta">
      <ToneChip v-if="away" :tone="thing.status === 'wanted' ? 'warning' : 'neutral'" compact>
        {{ STATUS_LABELS[thing.status].toLowerCase() }}
      </ToneChip>
      <ToneChip v-if="flag" tone="warning" compact>{{ flag }}</ToneChip>
      <span v-if="thing.asset_label" class="t-mono t-dim t-row__asset">{{
        thing.asset_label
      }}</span>
      <ThingPath v-if="showsPath" :path="thing.path" />
      <span v-else-if="metaText" class="t-line">{{ metaText }}</span>
    </span>
    <template #trailing>
      <span class="t-trail">
        <span v-if="figure" class="t-mono t-strong t-row__trailing t-row__total" :title="figure">{{
          figure
        }}</span>
        <span v-else-if="thing.children_count" class="t-mono t-muted t-row__trailing">
          {{ insideText(thing.children_count) }}
        </span>
        <n-icon :size="16" class="t-dim"><ChevronForwardOutline /></n-icon>
      </span>
    </template>
  </Row>
</template>
