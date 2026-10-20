<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  EmptyState,
  InlineNotice,
  LoadingState,
  PageCard,
  PageHeader,
  PageShell,
  SectionHeader,
  SoftButton,
  ToneChip,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { BuiltinClass } from '../../api/contracts'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const items = ref<BuiltinClass[]>([])
const loading = ref(true)
const failure = ref('')

const cls = computed(() => items.value.find((item) => item.key === route.params.block) ?? null)
const subtitle = computed(() => {
  const count = cls.value?.things_count ?? 0
  return `Built-in · ${count} ${count === 1 ? 'thing shows' : 'things show'} it`
})

const TYPE_LABELS: Record<string, string> = {
  text: 'Text',
  number: 'Number',
  date: 'Date',
  money: 'Price and currency',
}

onMounted(async () => {
  try {
    items.value = (await api.builtinClasses()).items
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The class could not be loaded')
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <PageShell :padding-bottom="48">
    <LoadingState v-if="loading" label="Loading…" />
    <PageCard v-else-if="!cls">
      <EmptyState
        :title="failure ? 'Something went wrong' : 'No such class'"
        :description="failure || 'There is no built-in class by that name.'"
      >
        <template #actions>
          <SoftButton @click="router.push('/classes')">All classes</SoftButton>
        </template>
      </EmptyState>
    </PageCard>

    <template v-else>
      <PageHeader eyebrow="Class" :title="cls.name" :subtitle="subtitle" />
      <InlineNotice tone="info" class="b-gap">
        Every thing has these fields: they cannot be renamed, retyped or deleted. To hide them on
        one thing, open its ⋮ on the thing's page and pick Remove from this thing.
      </InlineNotice>
      <PageCard>
        <SectionHeader title="Fields" size="sm">
          <template #actions><ToneChip compact>Built-in</ToneChip></template>
        </SectionHeader>
        <div class="inator-page-card__body">
          <dl class="t-kv">
            <template v-for="field in cls.fields" :key="field.key">
              <dt>{{ field.name }}</dt>
              <dd class="t-muted">{{ TYPE_LABELS[field.type] ?? field.type }}</dd>
            </template>
          </dl>
        </div>
      </PageCard>
    </template>
  </PageShell>
</template>

<style scoped>
.b-gap {
  margin-bottom: var(--inator-page-section-gap, 16px);
}
</style>
