<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ActionMenu,
  type ActionMenuItem,
  type ActionMenuOption,
  Button,
  Card,
  CardAction,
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
  SectionHeader,
  SelectionBar,
  ToneChip,
  icons,
  IK_MOBILE_BREAKPOINT,
  useMediaQuery,
  useRowSelection,
  useSelectionMode,
  useStoredChoice,
  useToast,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../../api/client'
import type { BuiltinClass, ClassImported, ThingClass } from '../../api/contracts'
import ClassImportDialog from '../../components/ClassImportDialog.vue'
import ThingAvatar from '../../components/ThingAvatar.vue'
import { CLASS_FILE_MIME, classFileName, writeClassFile } from '../../lib/classFile'
import {
  CLASS_TEMPLATES,
  classSummary,
  exampleSlug,
  matchesWords,
  searchWords,
} from '../../lib/classes'
import { loadDataFormat } from '../../lib/dataFormat'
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
// The example classes (Server, Phone, Lens…): read only, each duplicated
// into a class of the user's own from its page. A group of their own at the
// bottom, folded until opened (the choice is remembered); a search looks
// through the workspace's classes, not through them.
const exampleChoice = useStoredChoice('thinginator.classes.examples', ['hidden', 'shown'], 'hidden')
const examplesOpen = computed(() => exampleChoice.value === 'shown')
function toggleExamples() {
  exampleChoice.value = exampleChoice.value === 'shown' ? 'hidden' : 'shown'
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

// Export: all custom classes, or the ones picked (Select classes…), each
// with the classes it refers to; as a YAML file, with the order the
// workspace gave the built-in classes' fields when it gave one and it is asked.
const toast = useToast()
const phone = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)
const sel = useRowSelection(shownClasses, shownClasses)
const { selecting, toggleSelecting, onRow } = useSelectionMode(sel, phone, (cls) =>
  router.push(`/classes/${cls.id}`),
)
const exporting = ref(false)
const importing = ref(false)
const builtinOrdered = computed(() => builtins.value.some((cls) => cls.updated_at !== null))
const pickedCount = computed(() => (selecting.value ? sel.pickedItems.value.length : 0))

function exportOptions(picked: boolean): ActionMenuOption[] {
  const scope = picked
    ? `${pickedCount.value} selected`
    : `All ${classes.value.length} ${classes.value.length === 1 ? 'class' : 'classes'}`
  const files: ActionMenuItem[] = [{ key: 'yaml', label: 'YAML file' }]
  if (builtinOrdered.value)
    files.push({ key: 'builtin', label: 'YAML file with built-in field order' })
  const options: ActionMenuOption[] = [
    { type: 'group', key: 'scope', label: scope, children: files },
  ]
  if (!picked)
    options.push(
      { type: 'divider', key: 'line' },
      { key: 'select', label: 'Select classes…', disabled: !classes.value.length },
    )
  return options
}
const headerExport = computed(() => exportOptions(pickedCount.value > 0))
const barExport = computed(() => exportOptions(true))

function exportPick(key: string | number) {
  if (key === 'select') {
    if (!selecting.value) toggleSelecting()
    return
  }
  void exportFile(key === 'builtin')
}

async function exportFile(builtinOrder: boolean) {
  const picked = selecting.value ? sel.pickedItems.value : []
  exporting.value = true
  try {
    const [file, codec] = await Promise.all([
      api.exportClasses(
        picked.map((cls) => cls.id),
        builtinOrder,
      ),
      loadDataFormat(),
    ])
    downloadBlob(
      new Blob([writeClassFile(codec, file)], { type: CLASS_FILE_MIME }),
      classFileName(file),
    )
    const chosen = new Set(picked.map((cls) => cls.name))
    const added = picked.length ? file.classes.filter((cls) => !chosen.has(cls.name)) : []
    if (added.length)
      toast.info(
        `Also exported ${added.map((cls) => cls.name).join(', ')}: the selected classes refer to ${added.length === 1 ? 'it' : 'them'}`,
      )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The classes could not be exported'))
  } finally {
    exporting.value = false
  }
}

function imported(result: ClassImported) {
  const said = [
    ...(result.created.length ? [`${result.created.length} created`] : []),
    ...(result.replaced.length ? [`${result.replaced.length} replaced`] : []),
    ...(result.skipped.length ? [`${result.skipped.length} skipped`] : []),
  ]
  toast.success(`Classes imported: ${said.join(', ') || 'field order set'}`)
  void load()
}

// Esc leaves selection unless a dialog over the page takes it.
function onKey(event: KeyboardEvent) {
  if (event.key !== 'Escape' || !selecting.value || event.defaultPrevented) return
  if (document.querySelector('dialog[open]')) return
  toggleSelecting()
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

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
        <Button v-if="canEdit" variant="quiet" @click="importing = true">
          <template #icon><Icon name="upload" /></template>
          Import
        </Button>
        <ActionMenu
          :options="headerExport"
          label="Export"
          aria-label="Export classes"
          :disabled="!classes.length && !builtinOrdered"
          @select="exportPick"
        >
          <template #icon><Icon name="download" /></template>
        </ActionMenu>
        <PageAction v-if="canEdit && !selecting" label="New class" to="/classes/new">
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
          :description="`Nothing has “${query.trim()}” in its name, description or fields.`"
        />
      </Card>
      <Card v-else-if="shownClasses.length">
        <CardRows>
          <Row
            v-for="cls in shownClasses"
            :key="cls.id"
            :selected="selecting ? sel.picked.value.has(cls.id) : undefined"
            @activate="onRow($event, cls)"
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
        <SectionHeader
          title="Built-in"
          :hint="String(searching ? shownBuiltins.length : builtins.length)"
          size="sm"
        >
          <template #actions>
            <CardAction
              :label="builtinOpen ? 'Hide built-in classes' : 'Show built-in classes'"
              :aria-expanded="builtinOpen"
              :aria-controls="builtinOpen ? 'c-builtin-rows' : undefined"
              :disabled="searching"
              class="c-group__toggle"
              @click="toggleBuiltin"
            >
              <icons.expand />
            </CardAction>
          </template>
        </SectionHeader>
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
      <section v-if="!searching" class="c-group">
        <SectionHeader title="Examples" :hint="String(CLASS_TEMPLATES.length)" size="sm">
          <template #actions>
            <CardAction
              :label="examplesOpen ? 'Hide example classes' : 'Show example classes'"
              :aria-expanded="examplesOpen"
              :aria-controls="examplesOpen ? 'c-example-rows' : undefined"
              class="c-group__toggle"
              @click="toggleExamples"
            >
              <icons.expand />
            </CardAction>
          </template>
        </SectionHeader>
        <Card v-if="examplesOpen" id="c-example-rows">
          <CardRows>
            <Row
              v-for="example in CLASS_TEMPLATES"
              :key="example.name"
              :to="`/classes/examples/${exampleSlug(example)}`"
            >
              <template #leading><ThingAvatar :name="example.name" /></template>
              <span class="c-list__name">
                <span class="t-line t-strong">{{ example.name }}</span>
                <ToneChip compact>Example</ToneChip>
              </span>
              <span class="t-meta"
                ><span class="t-line">{{
                  example.fields.map((field) => field.name).join(", ")
                }}</span></span
              >
              <template #trailing>
                <Icon name="forward" :size="16" class="t-dim" />
              </template>
            </Row>
          </CardRows>
        </Card>
      </section>
    </template>
    <SelectionBar
      v-if="selecting"
      :count="sel.count.value"
      :all-picked="sel.allPicked.value"
      :busy="exporting"
      label="Selected classes"
      @pick-all="sel.pickAll"
      @done="toggleSelecting"
    >
      <template #actions>
        <ActionMenu
          :options="barExport"
          label="Export"
          aria-label="Export the selected classes"
          size="small"
          align="start"
          :disabled="!sel.count.value || exporting"
          @select="exportPick"
        >
          <template #icon><Icon name="download" /></template>
        </ActionMenu>
      </template>
    </SelectionBar>
    <ClassImportDialog v-if="canEdit && importing" v-model:show="importing" @imported="imported" />
  </PageShell>
</template>

<style scoped>
.c-group {
  display: grid;
  gap: 8px;
}
/* The fold's chevron points down while folded, up while open. */
.c-group__toggle :deep(svg) {
  transition: transform 0.15s ease;
}
.c-group__toggle[aria-expanded='true'] :deep(svg) {
  transform: rotate(180deg);
}
@media (prefers-reduced-motion: reduce) {
  .c-group__toggle :deep(svg) {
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
