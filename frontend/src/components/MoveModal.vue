<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { NIcon } from 'naive-ui'
import { ArrowUpOutline } from '@vicons/ionicons5'
import {
  InlineNotice,
  InteractiveRow,
  LoadingState,
  ModalCard,
  SearchInput,
  ToneChip,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { Thing, ThingSummary } from '../api/contracts'
import ThingAvatar from './ThingAvatar.vue'
import ThingPath from './ThingPath.vue'

const props = defineProps<{ thing: Thing }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ moved: [thing: Thing] }>()

const query = ref('')
const candidates = ref<ThingSummary[]>([])
// The Thing itself and what is inside it (its first 200): moving into one of them would
// close a loop. Past 200 the list may offer one, and the server refuses that move.
const blocked = ref(new Set<string>())
const loading = ref(false)
const moving = ref('')
const failure = ref('')
let searchTimer: ReturnType<typeof setTimeout> | undefined
let generation = 0

const shown = computed(() => candidates.value.filter((item) => !blocked.value.has(item.id)))

async function search() {
  const mine = ++generation
  loading.value = true
  try {
    const q = query.value.trim()
    // Places first: without a search the list offers the places, with one anything matches.
    const page = await api.listThings(q ? { q, limit: 50 } : { is_place: true, limit: 100 })
    if (mine === generation) candidates.value = page.items
  } catch (error) {
    if (mine === generation)
      failure.value = requestFailureMessage(error, 'Things could not be loaded')
  } finally {
    if (mine === generation) loading.value = false
  }
}

watch(show, async (open) => {
  if (!open) return
  query.value = ''
  failure.value = ''
  blocked.value = new Set([props.thing.id])
  void search()
  try {
    const inside = await api.listThings({ within: props.thing.id, limit: 200 })
    blocked.value = new Set([props.thing.id, ...inside.items.map((item) => item.id)])
  } catch {
    // The server refuses a loop anyway.
  }
})

watch(query, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(search, 250)
})
onBeforeUnmount(() => clearTimeout(searchTimer))

async function moveTo(parentId: string | null) {
  if (parentId === props.thing.parent_id) return
  moving.value = parentId ?? 'top'
  failure.value = ''
  try {
    const moved = await api.moveThing(props.thing.id, parentId)
    emit('moved', moved)
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The thing could not be moved')
  } finally {
    moving.value = ''
  }
}
</script>

<template>
  <ModalCard v-model:show="show" :title="`Move ${thing.name}`" size="compact" class="t-modal--tall">
    <div class="t-move">
      <SearchInput
        v-model="query"
        placeholder="Search a place or thing…"
        aria-label="Search where to move"
      />
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <div class="t-modal-bleed">
        <InteractiveRow :disabled="thing.parent_id === null || !!moving" @activate="moveTo(null)">
          <template #leading>
            <span class="t-move__top"
              ><n-icon :size="16"><ArrowUpOutline /></n-icon></span
            >
          </template>
          <span class="t-line t-strong">Top level</span>
          <span class="t-meta"><span class="t-line">Not inside anything</span></span>
          <template v-if="thing.parent_id === null" #trailing>
            <ToneChip compact>here now</ToneChip>
          </template>
        </InteractiveRow>
        <InteractiveRow
          v-for="(item, index) in shown"
          :key="item.id"
          :last="index === shown.length - 1"
          :disabled="item.id === thing.parent_id || !!moving"
          @activate="moveTo(item.id)"
        >
          <template #leading>
            <ThingAvatar :name="item.name" :place="item.is_place" />
          </template>
          <span class="t-line t-strong">{{ item.name }}</span>
          <span class="t-meta">
            <ThingPath v-if="item.path.length" :path="item.path" />
            <span v-else class="t-line">Top level</span>
          </span>
          <template v-if="item.id === thing.parent_id" #trailing>
            <ToneChip compact>here now</ToneChip>
          </template>
        </InteractiveRow>
        <LoadingState v-if="loading && !shown.length" size="compact" label="Looking…" />
        <p v-else-if="!shown.length" class="t-empty t-move__none">
          {{
            query.trim() ? 'Nothing else matches.' : 'No places yet: search for any thing to put it inside.'
          }}
        </p>
      </div>
    </div>
  </ModalCard>
</template>

<style scoped>
.t-move {
  display: grid;
  gap: 12px;
}
.t-move__top {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: var(--color-surface-2);
  color: var(--color-text-muted);
}
.t-move__none {
  padding: 12px 16px;
}
</style>
