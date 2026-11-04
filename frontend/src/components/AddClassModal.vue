<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import { AddOutline } from '@vicons/ionicons5'
import { InlineNotice, InteractiveRow, ToneChip } from '@inator/ui-kit'
import { Loading, Modal, SearchInput } from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { BuiltinBlock, Thing, ThingClass } from '../api/contracts'
import { BUILTIN_NAMES, builtinSummary, hiddenBuiltins } from '../lib/builtin'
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

const matches = (name: string) => {
  const q = query.value.trim().toLocaleLowerCase()
  return !q || name.toLocaleLowerCase().includes(q)
}
const offered = computed(() => {
  const applied = new Set(props.thing.classes.map((cls) => cls.id))
  return classes.value.filter((cls) => !applied.has(cls.id) && matches(cls.name))
})
// The built-in classes this Thing hides come first: adding one shows it again, empty.
const builtins = computed(() =>
  hiddenBuiltins(props.thing).filter((block) => matches(BUILTIN_NAMES[block])),
)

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

async function showBuiltin(block: BuiltinBlock) {
  busy.value = block
  failure.value = ''
  try {
    emit('applied', await api.showBuiltin(props.thing.id, block))
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, `${BUILTIN_NAMES[block]} could not be added`)
  } finally {
    busy.value = ''
  }
}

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
  <!-- `tall`: the list filters as one types and keeps one height. -->
  <Modal v-model:show="show" :title="`Add a class to ${thing.name}`" size="compact" tall>
    <div class="a-sheet">
      <SearchInput v-model="query" placeholder="Search classes…" aria-label="Search classes" />
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <Loading v-if="loading && !classes.length" compact label="Loading…" />
      <div class="t-modal-bleed">
        <InteractiveRow
          v-for="block in builtins"
          :key="block"
          :disabled="!!busy"
          @activate="showBuiltin(block)"
        >
          <template #leading><ThingAvatar :name="BUILTIN_NAMES[block]" /></template>
          <span class="a-name">
            <span class="t-line t-strong">{{ BUILTIN_NAMES[block] }}</span>
            <ToneChip compact>Built-in</ToneChip>
          </span>
          <span class="t-meta"><span class="t-line">{{ builtinSummary(thing, block) }}</span></span>
        </InteractiveRow>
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
  </Modal>
</template>

<style scoped>
.a-sheet {
  display: grid;
  gap: 12px;
}
.a-name {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 8px;
  min-width: 0;
}
/* The chip goes under a name too long for the row, never cuts it short. */
.a-name > :last-child {
  flex: none;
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
