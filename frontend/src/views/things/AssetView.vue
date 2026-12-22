<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardContent,
  createLatestRequestGate,
  EmptyState,
  InlineNotice,
  Loading,
  PageHeader,
  PageShell,
} from '@inator3000/ui-kit/v2'
import { isNotFoundFailure, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import type { Thing } from '../../api/contracts'
import ThingFormModal from '../../components/ThingFormModal.vue'
import { assetLabel, parseAssetId } from '../../lib/assetIds'

// A printed label's link (`/a/000-001`, as Homebox made them): straight on to its Thing.
const route = useRoute()
const router = useRouter()

const written = computed(() => String(route.params.asset ?? ''))
const assetId = computed(() => parseAssetId(written.value))
const label = computed(() => (assetId.value === null ? written.value : assetLabel(assetId.value)))
const state = ref<'loading' | 'missing' | 'failed'>('loading')
const failure = ref('')
const creating = ref(false)

// The page was left, or shows another label, before the answer came: it is dropped.
const gate = createLatestRequestGate()
onBeforeUnmount(gate.invalidate)
async function resolve() {
  const request = gate.start()
  state.value = 'loading'
  if (assetId.value === null) {
    state.value = 'missing'
    return
  }
  try {
    const thing = await api.thingByAsset(String(assetId.value))
    if (!request.isCurrent()) return
    await router.replace(`/things/${thing.id}`)
  } catch (error) {
    if (!request.isCurrent()) return
    if (isNotFoundFailure(error)) {
      state.value = 'missing'
    } else {
      failure.value = requestFailureMessage(error, 'The label could not be looked up')
      state.value = 'failed'
    }
  }
}

function created(thing: Thing) {
  void router.replace(`/things/${thing.id}`)
}
// An import may bring this label's Thing; look again once its summary is closed,
// not as it finishes, since finding the Thing leaves the page and the summary with it.
function afterImport(ran: boolean) {
  if (ran) void resolve()
}

watch(written, () => void resolve(), { immediate: true })
</script>

<template>
  <PageShell>
    <Loading v-if="state === 'loading'" :label="`Looking up ${label}…`" />
    <template v-else>
      <PageHeader :title="`Asset ${label}`" />
      <Card>
        <CardContent v-if="state === 'failed'">
          <InlineNotice tone="error">{{ failure }}</InlineNotice>
          <div class="t-asset__retry">
            <Button @click="resolve">Try again</Button>
          </div>
        </CardContent>
        <EmptyState
          v-else-if="assetId === null"
          :title="`${label} is not an asset number`"
          description="Asset numbers look like 000-123."
        >
          <template #actions>
            <Button variant="primary" to="/things">All things</Button>
          </template>
        </EmptyState>
        <EmptyState
          v-else
          :title="`No thing has ${label} yet`"
          description="The label may belong to something not added here yet."
        >
          <template #actions>
            <Button to="/things">All things</Button>
            <Button variant="primary" @click="creating = true"
              >Create a thing with this number</Button
            >
          </template>
        </EmptyState>
      </Card>
    </template>
    <ThingFormModal
      v-model:show="creating"
      :initial="{ asset: label }"
      @saved="created"
      @import-closed="afterImport"
    />
  </PageShell>
</template>

<style scoped>
.t-asset__retry {
  margin-top: 12px;
}
</style>
