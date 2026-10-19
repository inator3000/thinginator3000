<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import { AddOutline } from '@vicons/ionicons5'
import {
  InlineNotice,
  InteractiveRow,
  LoadingState,
  ResponsiveDrawer,
  SearchInput,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { Thing, ThingClass } from '../api/contracts'
import { classSummary } from '../lib/classes'
import ThingAvatar from './ThingAvatar.vue'

const props = defineProps<{ thing: Thing }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ applied: [thing: Thing] }>()
const router = useRouter()

const classes = ref<ThingClass[]>([])
const query = ref('')
const loading = ref(false)
const busy = ref('')
const failure = ref('')

const offered = computed(() => {
  const applied = new Set(props.thing.classes.map((cls) => cls.id))
  const q = query.value.trim().toLocaleLowerCase()
  return classes.value.filter(
    (cls) => !applied.has(cls.id) && (!q || cls.name.toLocaleLowerCase().includes(q)),
  )
})

watch(show, async (open) => {
  if (!open) return
  query.value = ''
  failure.value = ''
  loading.value = true
  try {
    classes.value = (await api.classes()).items
  } catch (error) {
    failure.value = requestFailureMessage(error, 'Classes could not be loaded')
  } finally {
    loading.value = false
  }
})

async function apply(cls: ThingClass) {
  busy.value = cls.id
  failure.value = ''
  try {
    emit('applied', await api.applyClass(props.thing.id, cls.id))
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The class could not be added')
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <ResponsiveDrawer
    v-model="show"
    :title="`Add a class to ${thing.name}`"
    :width="480"
    height-preset="viewport"
  >
    <div class="a-sheet">
      <SearchInput v-model="query" placeholder="Search classes…" aria-label="Search classes" />
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <LoadingState v-if="loading && !classes.length" size="compact" label="Loading…" />
      <div class="a-list">
        <InteractiveRow
          v-for="cls in offered"
          :key="cls.id"
          :disabled="!!busy"
          @activate="apply(cls)"
        >
          <template #leading><ThingAvatar :name="cls.name" /></template>
          <span class="t-line t-strong">{{ cls.name }}</span>
          <span class="t-meta"><span class="t-line">{{ classSummary(cls) }}</span></span>
        </InteractiveRow>
        <InteractiveRow last @activate="router.push('/classes/new')">
          <template #leading>
            <span class="a-plus"
              ><n-icon :size="16"><AddOutline /></n-icon></span
            >
          </template>
          <span class="t-line t-brand">New class</span>
          <span class="t-meta"
            ><span class="t-line">{{
              classes.length ? 'A template of your own' : 'No classes yet: start from a template'
            }}</span></span
          >
        </InteractiveRow>
      </div>
    </div>
  </ResponsiveDrawer>
</template>

<style scoped>
.a-sheet {
  display: grid;
  gap: 12px;
}
.a-list {
  margin: 0 -16px;
}
.a-plus {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px dashed var(--color-brand);
  border-radius: 9px;
  color: var(--color-brand);
}
</style>
