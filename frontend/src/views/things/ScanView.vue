<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'
import {
  Button,
  Card,
  CardContent,
  CardEmpty,
  CardHeader,
  CardRows,
  Icon,
  PageHeader,
  PageShell,
  Row,
  SegmentedPicker,
  TextInput,
  ToneChip,
  useMediaQuery,
} from '@inator3000/ui-kit/v2'
import { CodeScanner } from '@inator3000/ui-kit/codes'
import '@inator3000/ui-kit/codes.css'
import ThingRow from '../../components/ThingRow.vue'
import ThingsSelectionBar from '../../components/ThingsSelectionBar.vue'
import CameraTrouble from './scan/CameraTrouble.vue'
import ScanArCards from './scan/ScanArCards.vue'
import ScanResult from './scan/ScanResult.vue'
import ScanSoundToggle from './scan/ScanSoundToggle.vue'
import { type Mode, useScan } from './scan/useScan'

// Scan: first the mode, across the page, for the camera and the label
// number alike; then two columns: at the left what works on any computer,
// the label number and the recent scans (and a read code that found no
// Thing, saying why); at the right the camera in a card of its own.
// Open opens the Thing a code (or a typed number) leads to as soon as it is
// found; What's inside leaves the camera on and puts a card under each of our
// codes in view, the Thing's name and what is directly inside it, a tap
// opening it; Scan several gathers the Things read into the Selection (in
// place of the recent scans), each once, and the Things page's bar acts on
// them all: Move, Status, Add to list, … The selection is the account's on
// the server: another device sees it and adds to it. With no camera the right card
// shrinks to a line and a drawing; the left one does the work. On a phone
// the camera comes first, the number and the lists under it. A speaker in
// the page header's top-right corner turns Scan several's beep off and on.
const acting = ref(false)
const scan = useScan(() => acting.value)
const { mode, camera, result, typed, cards, recents, selection, took, lit } = scan
watch(acting, (now) => {
  if (now) scan.acting()
})
// The three modes share the page's width equally; narrower than a 360
// phone (a 390 one at Android's 130 % page zoom lays the page out 300
// wide) by their short names.
const narrow = useMediaQuery('(max-width: 359px)')
const SHORT: Record<Mode, string> = { open: 'Open', look: 'Inside', several: 'Several' }
const shortTabs = scan.tabs.map((tab) => ({ ...tab, label: SHORT[tab.value] }))
const problem = computed(() =>
  camera.value === 'starting' || camera.value === 'live' ? null : camera.value,
)
// A camera problem is told in the card, as tall as its words and steps,
// not in the scanner's frame (the camera's height, its problem drawn over
// it): the scanner stays, hidden, and Try again starts it again. The alert
// that tells it is always there, so a screen reader announces it as it
// comes, as the scanner's own alert was.
const scanner = useTemplateRef<InstanceType<typeof CodeScanner>>('scanner')
const retry = () => void scanner.value?.start()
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
    <PageHeader title="Scan" description="A label’s QR code or its number opens its thing.">
      <!-- Only Scan several beeps (useScan's collect); in Open and What's inside
           the speaker keeps its place, unseen and out of reach, so the
           header is as tall in every mode and the picker under it stays put. -->
      <template #actions>
        <ScanSoundToggle
          :class="{ 't-scan__sound--away': mode !== 'several' }"
          :inert="mode !== 'several'"
        />
      </template>
    </PageHeader>
    <SegmentedPicker
      class="t-scan__modes"
      :model-value="mode"
      :options="narrow ? shortTabs : scan.tabs"
      fit="equal"
      aria-label="What a code does"
      @update:model-value="(value: Mode) => scan.setMode(value)"
    />
    <div class="t-scan">
      <div class="t-scan__side">
        <ScanResult
          v-if="result && mode !== 'several'"
          ref="resultCard"
          class="t-scan__result"
          :entry="result"
          @open="scan.go(result.code)"
          @again="scan.clearResult()"
        />
        <Card>
          <CardHeader title="Find a label">
            <template #icon><Icon name="search" /></template>
          </CardHeader>
          <CardContent>
            <form class="t-scan__typed" @submit.prevent="scan.submitTyped">
              <TextInput
                v-model="typed"
                mono
                placeholder="000-042"
                aria-label="Label number or text"
                autocomplete="off"
              />
              <Button type="submit" variant="primary" :disabled="!typed.trim()">{{
                mode === 'several' ? 'Add' : 'Find'
              }}</Button>
            </form>
            <p class="t-scan__hint"
              >The number under the code: 000-042, 42, or a Homebox label’s link.</p
            >
          </CardContent>
        </Card>
        <Card v-if="mode === 'several'" class="t-scan__selection">
          <CardHeader title="Selection" :aside="selection.length ? String(selection.length) : ''" />
          <CardRows v-if="selection.length">
            <ThingRow
              v-for="one in selection"
              :key="one.id"
              :thing="one"
              link
              :thumb-size="32"
              placeholder="photo"
              :class="{ 't-scan__flash': lit === one.id }"
            >
              <template #actions>
                <Button
                  icon-only
                  size="small"
                  variant="quiet"
                  :disabled="acting"
                  :aria-label="`Remove “${one.name}” from the selection`"
                  @click="scan.drop(one.id)"
                >
                  <template #icon><Icon name="close" /></template>
                </Button>
              </template>
            </ThingRow>
          </CardRows>
          <CardEmpty v-else :interactive="false"
            >Scan labels one after another: each thing joins the selection once, and the bar then
            moves them, sets their status or puts them in a list.</CardEmpty
          >
        </Card>
        <Card v-else>
          <CardHeader title="Recent scans" :aside="recents.length ? String(recents.length) : ''" />
          <CardRows v-if="recents.length">
            <Row v-for="one in recents" :key="one.to" :to="one.to">
              <template #leading>
                <ToneChip>{{ one.label || '—' }}</ToneChip>
              </template>
              <span class="t-line">{{ one.name }}</span>
              <span class="t-meta"><span class="t-line">{{ one.where || 'No place' }}</span></span>
              <template #trailing>
                <span class="t-meta t-scan__at">{{ ago(one.at) }}</span>
              </template>
            </Row>
          </CardRows>
          <CardEmpty v-else :interactive="false"
            >The things you scan here show up here, newest first.</CardEmpty
          >
        </Card>
      </div>
      <Card class="t-scan__camera-card">
        <CardHeader title="Camera">
          <template #icon><Icon name="camera" /></template>
        </CardHeader>
        <CardContent>
          <div role="alert">
            <div v-if="problem" class="t-scan__trouble">
              <CameraTrouble :problem="problem" :retry="retry" :row="problem === 'none'" />
            </div>
          </div>
          <CodeScanner
            v-show="!problem"
            ref="scanner"
            class="t-scan__camera"
            :active="!scan.leaving.value"
            storage-key="thinginator.scan.camera"
            @code="scan.onCode"
            @codes="scan.onCodes"
            @problem="scan.onProblem"
          >
            <template #overlay>
              <ScanArCards :cards="cards" @open="(entry) => scan.go(entry.code)" />
            </template>
          </CodeScanner>
          <p v-if="!problem" class="t-scan__hint">
            {{
              mode === 'open'
                ? 'Hold a label’s code in the square to open its thing.'
                : mode === 'look'
                  ? 'Point at a box’s code: a card shows what is inside it.'
                  : 'Hold the labels’ codes in the square one after another.'
            }}
          </p>
          <p v-if="mode === 'several'" class="t-scan__took" role="status">{{ took }}</p>
        </CardContent>
      </Card>
    </div>
    <ThingsSelectionBar
      v-if="mode === 'several' && selection.length"
      v-model:busy="acting"
      :picked="selection"
      :all-picked="true"
      :pick-all="false"
      done-label="Clear the selection"
      @done="scan.clearSelection()"
      @finish="scan.acted"
    />
  </PageShell>
</template>

<style scoped>
.t-scan__sound--away {
  visibility: hidden;
}
.t-scan {
  width: 100%;
  display: grid;
  grid-template-columns: minmax(300px, 380px) minmax(0, 1fr);
  align-items: start;
  gap: 16px;
}
.t-scan__side {
  display: grid;
  gap: 16px;
}
.t-scan__camera {
  height: min(62dvh, 560px);
}
.t-scan__trouble {
  padding: 8px 0;
}
.t-scan__typed {
  display: flex;
  gap: 8px;
}
.t-scan__typed > :first-child {
  flex: 1 1 auto;
  min-width: 0;
}
/* Find keeps its word: the field gives way, not the button. */
.t-scan__typed > :last-child {
  flex: none;
}
.t-scan__hint {
  margin: 10px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-scan__at {
  white-space: nowrap;
}
.t-scan__modes {
  width: 100%;
}
/* A Thing just scanned: its row lit in the brand tone, fading over a
   second (its hover underlay, the row's own shape). */
.t-scan__flash::before {
  animation: t-scan-flash 1s ease-out;
}
@keyframes t-scan-flash {
  from {
    background: color-mix(in srgb, var(--color-brand) 32%, transparent);
  }
  to {
    background: transparent;
  }
}
@media (prefers-reduced-motion: reduce) {
  .t-scan__flash::before {
    animation: none;
    background: color-mix(in srgb, var(--color-brand) 22%, transparent);
  }
}
.t-scan__took {
  margin: 6px 0 0;
  font-size: 13px;
  font-weight: 500;
  min-height: 1lh;
}
@media (max-width: 900px) {
  .t-scan {
    grid-template-columns: minmax(0, 1fr);
  }
  .t-scan__camera-card {
    order: -1;
  }
  .t-scan__camera {
    height: min(52dvh, 440px);
  }
  /* Clear of the phone's floating tab bar, by the reach the kit measures
     and publishes (0 with the keyboard open), and a little air. */
  .t-scan__result {
    scroll-margin-bottom: calc(var(--ik-app-tabs-height, 0px) + 12px);
  }
}
</style>
