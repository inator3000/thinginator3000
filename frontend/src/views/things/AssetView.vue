<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ActionButton,
  EmptyState,
  InlineNotice,
  LoadingState,
  PageCard,
  PageHeader,
  PageShell,
  SoftButton,
} from '@inator/ui-kit'
import { isNotFoundFailure, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { Thing } from '../../api/contracts'
import ThingFormDrawer from '../../components/ThingFormDrawer.vue'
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

async function resolve() {
  state.value = 'loading'
  if (assetId.value === null) {
    state.value = 'missing'
    return
  }
  try {
    const thing = await api.thingByAsset(String(assetId.value))
    await router.replace(`/things/${thing.id}`)
  } catch (error) {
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

watch(written, () => void resolve(), { immediate: true })
</script>

<template>
  <PageShell>
    <LoadingState v-if="state === 'loading'" :label="`Looking up ${label}…`" />
    <template v-else>
      <PageHeader :title="`Asset ${label}`" />
      <PageCard>
        <InlineNotice v-if="state === 'failed'" tone="error">{{ failure }}</InlineNotice>
        <EmptyState
          v-else-if="assetId === null"
          :title="`${label} is not an asset number`"
          description="Asset numbers look like 000-123."
        >
          <template #actions>
            <ActionButton to="/things">All things</ActionButton>
          </template>
        </EmptyState>
        <EmptyState
          v-else
          :title="`No thing has ${label} yet`"
          description="The label may belong to something not added here yet."
        >
          <template #actions>
            <SoftButton to="/things">All things</SoftButton>
            <ActionButton @click="creating = true">Create a thing with this number</ActionButton>
          </template>
        </EmptyState>
        <div v-if="state === 'failed'" class="t-asset__retry">
          <SoftButton @click="resolve">Try again</SoftButton>
        </div>
      </PageCard>
    </template>
    <ThingFormDrawer v-model:show="creating" :initial="{ asset: label }" @saved="created" />
  </PageShell>
</template>

<style scoped>
.t-asset__retry {
  margin-top: 12px;
}
</style>
