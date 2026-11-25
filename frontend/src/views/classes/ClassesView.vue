<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardContent,
  CardRows,
  EmptyState,
  Icon,
  InlineNotice,
  Loading,
  PageAction,
  PageHeader,
  PageShell,
  Row,
  SearchInput,
  ToneChip,
  icons,
  useStoredChoice,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { BuiltinClass, ThingClass } from '../../api/contracts'
import ThingAvatar from '../../components/ThingAvatar.vue'
import { classSummary, matchesWords, searchWords } from '../../lib/classes'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const router = useRouter()
// A viewer of the workspace creates no class.
const canEdit = useSettingsStore().canEdit()
const classes = ref<ThingClass[]>([])
// Details and Purchase & warranty: a group of their own after the custom
// classes, folded until opened (the choice is remembered).
const builtins = ref<BuiltinClass[]>([])
const builtinChoice = useStoredChoice('thinginator.classes.builtin', ['hidden', 'shown'], 'hidden')
const query = ref('')
const words = computed(() => searchWords(query.value))
const searching = computed(() => words.value.length > 0)

const builtinFieldNames = (cls: BuiltinClass) => [
  ...cls.fields.filter((field) => !field.hidden).map((field) => field.name),
  ...cls.custom_fields.map((field) => field.name),
]
// A class is found by its name, its description and its fields' names.
const shownClasses = computed(() =>
  classes.value.filter((cls) =>
    matchesWords(words.value, [
      cls.name,
      cls.description ?? '',
      ...cls.fields.map((field) => field.name),
    ]),
  ),
)
const shownBuiltins = computed(() =>
  builtins.value.filter((cls) => matchesWords(words.value, [cls.name, ...builtinFieldNames(cls)])),
)
// While searching, a built-in class that matches shows whether the group is open or not.
const builtinOpen = computed(() => searching.value || builtinChoice.value === 'shown')
function toggleBuiltin() {
  builtinChoice.value = builtinChoice.value === 'shown' ? 'hidden' : 'shown'
}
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
    <PageHeader
      title="Classes"
      :description="
        classes.length
          ? `${classes.length} custom ${classes.length === 1 ? 'class' : 'classes'}`
          : ''
      "
      reserve-description
    >
      <template #actions>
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
      <Card v-if="classes.length || builtins.length">
        <CardContent padding="compact">
          <SearchInput
            v-model="query"
            clearable
            placeholder="Search classes and fields…"
            aria-label="Search classes"
          />
        </CardContent>
      </Card>
      <Card v-if="!classes.length && !failure && !searching">
        <EmptyState
          title="No classes of your own yet"
          description="A class is a template: a Server has a CPU, RAM and a PSU, a Display a size. Give a thing a class and its fields and slots appear on its page."
        >
          <template v-if="canEdit" #actions>
            <Button variant="primary" @click="router.push('/classes/new')">New class</Button>
          </template>
        </EmptyState>
      </Card>
      <Card v-else-if="searching && !shownClasses.length && !shownBuiltins.length">
        <EmptyState
          title="No class matches"
          :description="`Nothing has “${query.trim()}” in its name or its fields.`"
        />
      </Card>
      <Card v-else-if="shownClasses.length">
        <CardRows>
          <Row
            v-for="cls in shownClasses"
            :key="cls.id"
            @activate="router.push(`/classes/${cls.id}`)"
          >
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
      <section v-if="builtins.length && (!searching || shownBuiltins.length)" class="c-group">
        <button
          type="button"
          class="c-group__head"
          aria-controls="c-builtin-rows"
          :aria-expanded="builtinOpen"
          :disabled="searching"
          @click="toggleBuiltin"
        >
          <span class="c-group__title">Built-in</span>
          <span class="c-group__count t-mono">{{
            searching ? shownBuiltins.length : builtins.length
          }}</span>
          <Icon class="c-group__chevron" :size="16" aria-hidden="true"><icons.expand /></Icon>
        </button>
        <Card v-if="builtinOpen" id="c-builtin-rows">
          <CardRows>
            <Row
              v-for="cls in shownBuiltins"
              :key="cls.key"
              @activate="router.push(`/classes/built-in/${cls.key}`)"
            >
              <template #leading><ThingAvatar :name="cls.name" /></template>
              <span class="c-list__name">
                <span class="t-line t-strong">{{ cls.name }}</span>
                <ToneChip compact>Built-in</ToneChip>
              </span>
              <span class="t-meta"
                ><span class="t-line">{{ builtinFieldNames(cls).join(", ") }}</span></span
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
      </section>
    </template>
  </PageShell>
</template>

<style scoped>
.c-group {
  display: grid;
  gap: 8px;
}
/* The group's heading is its toggle: the whole line takes the press. */
.c-group__head {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 36px;
  padding: 0 4px;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--color-text-strong);
  font: inherit;
  font-size: 15px;
  font-weight: 600;
  text-align: left;
  cursor: pointer;
}
.c-group__head:disabled {
  cursor: default;
}
.c-group__head:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
.c-group__count {
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 500;
}
.c-group__chevron {
  margin-left: auto;
  color: var(--color-text-muted);
  transition: transform 0.15s ease;
}
.c-group__head[aria-expanded='true'] .c-group__chevron {
  transform: rotate(180deg);
}
@media (prefers-reduced-motion: reduce) {
  .c-group__chevron {
    transition: none;
  }
}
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
