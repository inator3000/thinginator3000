<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardContent,
  EmptyState,
  InlineNotice,
  PageHeader,
  PageShell,
} from '@inator/ui-kit/v2'
import ClassFieldsCard from '../../components/ClassFieldsCard.vue'
import { CLASS_TEMPLATES, draftFromTemplate, exampleSlug, findExample } from '../../lib/classes'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

// An example class, built in and read only: its fields as a class editor
// shows a viewer them, and Duplicate, which opens a new class made from it.
const route = useRoute()
const router = useRouter()
const canEdit = useSettingsStore().canEdit()

const example = computed(() => findExample(String(route.params.slug ?? '')))
// The classes a slot accepts, by name: the examples' own and every name a
// slot asks for (Storage: Drive, SSD, HDD or NVMe), as the duplicate looks
// for them among the workspace's classes.
const names = [
  ...new Set(
    CLASS_TEMPLATES.flatMap((item) => [
      item.name,
      ...item.fields.flatMap((field) => field.accepts ?? []),
    ]),
  ),
].map((name) => ({ id: name, name }))
const acceptsOptions = names.map((item) => ({ label: item.name, value: item.id }))
const draft = computed(() =>
  example.value
    ? { ...draftFromTemplate(example.value, names), name: example.value.name }
    : { name: '', description: '', fields: [] },
)
const subtitle = computed(() => {
  const fields = draft.value.fields
  const required = fields.filter((field) => field.type === 'item' && (field.min ?? 0) > 0).length
  const parts = ['Example', `${fields.length} ${fields.length === 1 ? 'field' : 'fields'}`]
  if (required) parts.push(`${required} required ${required === 1 ? 'slot' : 'slots'}`)
  return parts.join(' · ')
})

function duplicate() {
  if (example.value)
    void router.push({ path: '/classes/new', query: { from: exampleSlug(example.value) } })
}
</script>

<template>
  <PageShell>
    <Card v-if="!example">
      <EmptyState title="No such example" description="There is no example class by that name.">
        <template #actions>
          <Button @click="router.push('/classes')">All classes</Button>
        </template>
      </EmptyState>
    </Card>

    <template v-else>
      <PageHeader eyebrow="Class" :title="example.name" :description="subtitle">
        <template v-if="canEdit" #actions>
          <Button variant="primary" @click="duplicate">Duplicate</Button>
        </template>
      </PageHeader>

      <div class="t-cols">
        <div class="t-stack">
          <Card>
            <CardContent padding="even">
              <p class="e-description">{{ example.description }}</p>
            </CardContent>
          </Card>
          <ClassFieldsCard
            :fields="draft.fields"
            :errors="{}"
            :accepts-options="acceptsOptions"
            readonly
            empty="No fields."
          />
        </div>
        <div class="t-stack">
          <InlineNotice tone="info">
            A built-in example: it cannot be changed or given to a thing.
            <template v-if="canEdit">
              Duplicate makes a class of your own from it, to change as you like.</template
            >
          </InlineNotice>
        </div>
      </div>
    </template>
  </PageShell>
</template>

<style scoped>
.e-description {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
</style>
