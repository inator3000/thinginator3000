<script setup lang="ts">
import { computed, nextTick, useTemplateRef, watch } from 'vue'
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  Icon,
  PageHeader,
  PageShell,
  SegmentedPicker,
  TextInput,
} from '@inator/ui-kit/v2'
import { CodeScanner } from '@inator/ui-kit/codes'
import '@inator/ui-kit/codes.css'
import { useRouter } from 'vue-router'
import CameraTrouble from './scan/CameraTrouble.vue'
import ScanArCards from './scan/ScanArCards.vue'
import ScanResult from './scan/ScanResult.vue'
import { type Mode, useScan } from './scan/useScan'

// Scan, in two columns: at the left what works on any computer, the label
// number and the recent scans (and a read code's Thing, Open to go to it);
// at the right the camera in a card of its own, the mode in its header. Open
// shows the Thing a code (or a typed number) leads to; What's inside leaves
// the camera on and puts a card under each of our codes in view, the Thing's
// name and what is directly inside it, a tap opening it. With no camera the
// right card shrinks to a line and a drawing; the left one does the work. On
// a phone the camera comes first, the number and recents under it.
const scan = useScan()
const router = useRouter()
const { mode, camera, result, typed, cards, recents } = scan
const problem = computed(() =>
  camera.value === 'starting' || camera.value === 'live' ? null : camera.value,
)
// A Thing read lands under the camera on a phone: brought into view, above
// the bottom bar (its scroll margin), when it is not already; again once it
// is looked up, as what is inside it makes it taller.
const resultCard = useTemplateRef<InstanceType<typeof ScanResult>>('resultCard')
watch([result, () => result.value?.state], async ([now]) => {
  if (!now) return
  await nextTick()
  ;(resultCard.value?.$el as HTMLElement | undefined)?.scrollIntoView({ block: 'nearest' })
})
const ago = (at: number) => {
  const minutes = Math.round((Date.now() - at) / 60000)
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  return hours < 24 ? `${hours} h ago` : `${Math.round(hours / 24)} d ago`
}
</script>

<template>
  <PageShell>
    <PageHeader title="Scan" description="A label’s QR code or its number opens its thing." />
    <div class="v2" :class="{ 'v2--none': problem === 'none' }">
      <div class="v2__side">
        <ScanResult
          v-if="result"
          ref="resultCard"
          class="v2__result"
          :entry="result"
          @open="scan.go(result.code)"
          @again="scan.clearResult()"
        />
        <Card>
          <CardHeader title="Find a label">
            <template #icon><Icon name="search" /></template>
          </CardHeader>
          <CardContent>
            <form class="v2__typed" @submit.prevent="scan.submitTyped">
              <TextInput
                v-model="typed"
                mono
                placeholder="000-042"
                aria-label="Label number or text"
                autocomplete="off"
              />
              <Button type="submit" variant="primary" :disabled="!typed.trim()">Find</Button>
            </form>
            <p class="v2__hint"
              >The number under the code: 000-042, 42, or a Homebox label’s link.</p
            >
          </CardContent>
        </Card>
        <Card>
          <CardHeader title="Recent scans" :aside="recents.length ? String(recents.length) : ''" />
          <CardContent padding="compact">
            <ul v-if="recents.length" class="v2__recent">
              <li v-for="one in recents" :key="one.to">
                <button type="button" class="v2__recent-row" @click="router.push(one.to)">
                  <span class="v2__chip">{{ one.label || '—' }}</span>
                  <span class="v2__recent-text">
                    <span class="v2__recent-name">{{ one.name }}</span>
                    <span class="v2__recent-where">{{ one.where || 'No place' }}</span>
                  </span>
                  <span class="v2__recent-at">{{ ago(one.at) }}</span>
                </button>
              </li>
            </ul>
            <p v-else class="v2__empty">The things you scan here show up here, newest first.</p>
          </CardContent>
        </Card>
      </div>
      <Card class="v2__camera-card">
        <CardHeader title="Camera">
          <template #icon><Icon name="camera" /></template>
          <template #aside>
            <SegmentedPicker
              :model-value="mode"
              :options="scan.tabs"
              size="small"
              fit="content"
              aria-label="What a code does"
              @update:model-value="(value: Mode) => scan.setMode(value)"
            />
          </template>
        </CardHeader>
        <CardContent>
          <CodeScanner
            class="v2__camera"
            :class="{ 'v2__camera--problem': problem }"
            :active="!scan.leaving.value"
            storage-key="thinginator.scan.camera"
            @code="scan.onCode"
            @codes="scan.onCodes"
            @problem="scan.onProblem"
          >
            <template #overlay>
              <ScanArCards :cards="cards" @open="(entry) => scan.go(entry.code)" />
            </template>
            <template #problem="{ problem: now, retry }">
              <div class="v2__trouble">
                <CameraTrouble :problem="now" :retry="retry" :row="now === 'none'" />
              </div>
            </template>
          </CodeScanner>
          <p v-if="!problem" class="v2__hint">
            {{
              mode === 'open'
                ? 'Hold a label’s code in the square to see its thing.'
                : 'Point at a box’s code: a card shows what is inside it.'
            }}
          </p>
        </CardContent>
      </Card>
    </div>
  </PageShell>
</template>

<style scoped>
.v2 {
  width: 100%;
  display: grid;
  grid-template-columns: minmax(300px, 380px) minmax(0, 1fr);
  align-items: start;
  gap: 16px;
}
.v2__side {
  display: grid;
  gap: 16px;
}
.v2__camera {
  height: min(62dvh, 560px);
}
.v2__camera--problem :deep(.ik-scanner__frame) {
  background: var(--color-surface-inset);
  color: var(--color-text);
}
.v2--none .v2__camera {
  height: auto;
}
.v2--none .v2__camera :deep(.ik-scanner__frame) {
  min-height: 0;
}
.v2__trouble {
  display: grid;
  place-items: center;
  height: 100%;
  padding: 24px;
  overflow: auto;
}
.v2__typed {
  display: flex;
  gap: 8px;
}
.v2__typed > :first-child {
  flex: 1 1 auto;
  min-width: 0;
}
/* Find keeps its word: the field gives way, not the button. */
.v2__typed > :last-child {
  flex: none;
}
.v2__typed :deep(input) {
  font-size: 18px;
  letter-spacing: 0.04em;
}
.v2__hint,
.v2__empty {
  margin: 10px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.v2__empty {
  margin: 4px 8px 8px;
}
.v2__recent {
  display: grid;
  margin: 0;
  padding: 0;
  list-style: none;
}
.v2__recent-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 8px;
  border: 0;
  border-radius: 8px;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.v2__recent-row:hover {
  background: var(--color-surface-inset);
}
.v2__chip {
  flex: none;
  padding: 2px 7px;
  border-radius: 6px;
  background: var(--color-surface-inset);
  font-family: var(--inator-font-mono, ui-monospace, monospace);
  font-size: 12px;
  font-weight: 700;
}
.v2__recent-text {
  display: grid;
  flex: 1 1 auto;
  min-width: 0;
}
.v2__recent-name,
.v2__recent-where {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.v2__recent-name {
  font-size: 14px;
}
.v2__recent-where,
.v2__recent-at {
  color: var(--color-text-dim);
  font-size: 12px;
}
.v2__recent-at {
  flex: none;
}
@media (max-width: 900px) {
  .v2 {
    grid-template-columns: minmax(0, 1fr);
  }
  .v2__camera-card {
    order: -1;
  }
  .v2__camera {
    height: min(52dvh, 440px);
  }
  .v2__result {
    scroll-margin-bottom: 96px;
  }
}
</style>
