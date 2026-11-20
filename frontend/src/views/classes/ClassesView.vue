<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardRows,
  EmptyState,
  Icon,
  InlineNotice,
  Loading,
  PageAction,
  PageHeader,
  PageShell,
  Row,
  ToggleField,
  ToneChip,
  useStoredChoice,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { BuiltinClass, ThingClass } from '../../api/contracts'
import SubtitleLine from '../../components/SubtitleLine.vue'
import ThingAvatar from '../../components/ThingAvatar.vue'
import { classSummary } from '../../lib/classes'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const router = useRouter()
// A viewer of the workspace creates no class.
const canEdit = useSettingsStore().canEdit()
const classes = ref<ThingClass[]>([])
// Details and Purchase & warranty, listed first when shown.
const builtins = ref<BuiltinClass[]>([])
const builtinChoice = useStoredChoice('thinginator.classes.builtin', ['hidden', 'shown'], 'hidden')
const showBuiltin = computed({
  get: () => builtinChoice.value === 'shown',
  set: (shown: boolean) => (builtinChoice.value = shown ? 'shown' : 'hidden'),
})
const loading = ref(true)
const failure = ref('')

async function load() {
  loading.value = true
  failure.value = ''
  try {
    const [own, builtin] = await Promise.all([api.classes(), api.builtinClasses()])
    classes.value = own.items
    builtins.value = builtin.items
  } catch (error) {
    failure.value = requestFailureMessage(error, 'Classes could not be loaded')
  } finally {
    loading.value = false
  }
}

function usedBy(cls: Pick<ThingClass, 'things_count'>) {
  if (!cls.things_count) return 'unused'
  return `${cls.things_count} ${cls.things_count === 1 ? 'thing' : 'things'}`
}

onMounted(load)
</script>

<template>
  <PageShell>
    <PageHeader title="Classes">
      <template #description>
        <SubtitleLine
          :text="
            classes.length
              ? `${classes.length} custom ${classes.length === 1 ? 'class' : 'classes'}`
              : ''
          "
        />
      </template>
      <template #actions>
        <ToggleField v-model="showBuiltin" label="Show built-in" class="c-builtin" />
        <PageAction v-if="canEdit" label="New class" to="/classes/new">
          <template #icon><Icon name="add" /></template>
        </PageAction>
      </template>
    </PageHeader>

    <InlineNotice v-if="failure" tone="error">
      {{ failure }}
      <template #actions>
        <Button size="small" @click="load()">Try again</Button>
      </template>
    </InlineNotice>
    <Loading v-if="loading && !builtins.length" label="Loading classes…" />
    <template v-else>
      <Card v-if="showBuiltin && builtins.length">
        <CardRows>
          <Row
            v-for="cls in builtins"
            :key="cls.key"
            @activate="router.push(`/classes/built-in/${cls.key}`)"
          >
            <template #leading><ThingAvatar :name="cls.name" /></template>
            <span class="c-list__name">
              <span class="t-line t-strong">{{ cls.name }}</span>
              <ToneChip compact>Built-in</ToneChip>
            </span>
            <span class="t-meta"
              ><span class="t-line">{{
                [...cls.fields.filter((field) => !field.hidden), ...cls.custom_fields]
                  .map((field) => field.name)
                  .join(', ')
              }}</span></span
            >
            <template #trailing>
              <span class="t-trail">
                <span
                  class="t-mono t-row__trailing"
                  :class="cls.things_count ? 't-muted' : 't-dim'"
                  >{{
                    usedBy(cls)
                  }}</span
                >
                <Icon name="forward" :size="16" class="t-dim" />
              </span>
            </template>
          </Row>
        </CardRows>
      </Card>
      <Card v-if="!classes.length && !failure">
        <EmptyState
          title="No classes of your own yet"
          description="A class is a template: a Server has a CPU, RAM and a PSU, a Display a size. Give a thing a class and its fields and slots appear on its page."
        >
          <template v-if="canEdit" #actions>
            <Button variant="primary" @click="router.push('/classes/new')">New class</Button>
          </template>
        </EmptyState>
      </Card>
      <Card v-else-if="classes.length">
        <CardRows>
          <Row v-for="cls in classes" :key="cls.id" @activate="router.push(`/classes/${cls.id}`)">
            <template #leading><ThingAvatar :name="cls.name" /></template>
            <span class="t-line t-strong">{{ cls.name }}</span>
            <span class="t-meta"><span class="t-line">{{ classSummary(cls) }}</span></span>
            <template #trailing>
              <span class="t-trail">
                <span
                  class="t-mono t-row__trailing"
                  :class="cls.things_count ? 't-muted' : 't-dim'"
                  >{{
                    usedBy(cls)
                  }}</span
                >
                <Icon name="forward" :size="16" class="t-dim" />
              </span>
            </template>
          </Row>
        </CardRows>
      </Card>
    </template>
  </PageShell>
</template>

<style scoped>
.c-list__name {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 8px;
  min-width: 0;
}
/* The chip goes under a name too long for the row, never cuts it short. */
.c-list__name > :last-child {
  flex: none;
}
</style>
