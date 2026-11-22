<script setup lang="ts">
import { computed, reactive, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'
import { Button, PageHeader, PageShell, TextInput, TextTabs } from '@inator/ui-kit/v2'
import { CodeScanner, type ScannedCode as SeenCode } from '@inator/ui-kit/codes'
import '@inator/ui-kit/codes.css'
import { isNotFoundFailure } from '@inator/ui-kit/api'
import { api, workspaceStore } from '../../api/client'
import type { Thing, ThingListItem } from '../../api/contracts'
import { assetLabel } from '../../lib/assetIds'
import { readScannedCode, type ScannedCode } from '../../lib/thingCodes'

// Scan (the Things page's header, made for a phone): the camera, and what a
// code in it leads to. Open goes to it at once: our QR code to its Thing, a
// label number (a Homebox label's too) to the Thing that has it, anything
// else to the Things page searching for its text. What's inside leaves the
// camera on and puts a card under each of our codes in view: the Thing's
// name and what is directly inside it, a tap opening it ("AR", as Homebox
// has it). A number or text typed below does what a code would.
const router = useRouter()

type Mode = 'open' | 'look'
const MODE_KEY = 'thinginator.scan.mode'
const mode = ref<Mode>(readMode())
function readMode(): Mode {
  try {
    return localStorage.getItem(MODE_KEY) === 'look' ? 'look' : 'open'
  } catch {
    return 'open'
  }
}
function setMode(next: Mode) {
  mode.value = next
  try {
    localStorage.setItem(MODE_KEY, next)
  } catch {
    // Kept for this visit only.
  }
}
const tabs = [
  { value: 'open' as const, label: 'Open' },
  { value: 'look' as const, label: 'What’s inside' },
]

const leaving = ref(false)
function go(code: ScannedCode) {
  leaving.value = true
  void router.push(code.to)
}
function onCode(value: string) {
  if (mode.value === 'open' && !leaving.value) go(readScannedCode(value))
}

const typed = ref('')
function submitTyped() {
  const text = typed.value.trim()
  if (text) go(readScannedCode(text))
}

// What's inside: a look-up per code, kept for the visit.
interface Lookup {
  state: 'loading' | 'found' | 'missing' | 'elsewhere' | 'failed' | 'text'
  code: ScannedCode
  thing?: Thing
  inside?: ThingListItem[]
  insideTotal?: number
}
const lookups = reactive(new Map<string, Lookup>())
function lookup(value: string): Lookup {
  const known = lookups.get(value)
  if (known) return known
  const code = readScannedCode(value)
  const entry: Lookup = reactive({ state: 'loading', code })
  lookups.set(value, entry)
  if (code.kind === 'search') entry.state = 'text'
  else if (code.workspace && code.workspace !== String(workspaceStore.activeWorkspaceId ?? '')) {
    entry.state = 'elsewhere'
  } else void fill(entry, code)
  return entry
}
async function fill(entry: Lookup, code: Exclude<ScannedCode, { kind: 'search' }>) {
  try {
    const thing =
      code.kind === 'asset'
        ? await api.thingByAsset(String(code.assetId))
        : await api.getThing(code.id)
    entry.thing = thing
    if (thing.children_count > 0) {
      const page = await api.listThings({ parent_id: thing.id, limit: 6 })
      entry.inside = page.items
      entry.insideTotal = page.total ?? page.items.length
    } else {
      entry.inside = []
      entry.insideTotal = 0
    }
    entry.state = 'found'
  } catch (error) {
    entry.state = isNotFoundFailure(error) ? 'missing' : 'failed'
  }
}

// The codes in view, each kept a moment after it was last seen, so a card does
// not blink out when one look misses its code.
const KEEP_MS = 900
const inView = shallowRef<{ value: string; box: SeenCode['box']; seen: number }[]>([])
function onCodes(codes: SeenCode[]) {
  if (mode.value !== 'look') return
  const now = Date.now()
  const next = new Map(inView.value.map((one) => [one.value, one]))
  for (const code of codes) next.set(code.value, { value: code.value, box: code.box, seen: now })
  inView.value = [...next.values()].filter((one) => now - one.seen <= KEEP_MS)
}
const cards = computed(() =>
  mode.value === 'look' ? inView.value.map((one) => ({ ...one, lookup: lookup(one.value) })) : [],
)
const cardStyle = (box: SeenCode['box']) => ({
  left: `${box.left + box.width / 2}px`,
  top: `${box.top + box.height + 10}px`,
})
function cardTitle(entry: Lookup) {
  if (entry.thing) return entry.thing.name
  if (entry.code.kind === 'asset') return assetLabel(entry.code.assetId)
  if (entry.code.kind === 'search') return entry.code.text
  return 'A thing'
}
const moreInside = (entry: Lookup) => (entry.insideTotal ?? 0) - (entry.inside?.length ?? 0)
</script>

<template>
  <PageShell>
    <PageHeader title="Scan">
      <template #actions>
        <TextTabs
          :model-value="mode"
          :tabs="tabs"
          aria-label="What a code does"
          @update:model-value="setMode"
        />
      </template>
    </PageHeader>
    <div class="t-scan">
      <CodeScanner
        class="t-scan__camera"
        :active="!leaving"
        storage-key="thinginator.scan.camera"
        @code="onCode"
        @codes="onCodes"
      >
        <template #overlay>
          <button
            v-for="card in cards"
            :key="card.value"
            type="button"
            class="t-scan__card"
            :style="cardStyle(card.box)"
            @click="go(card.lookup.code)"
          >
            <span class="t-scan__card-title">{{ cardTitle(card.lookup) }}</span>
            <span v-if="card.lookup.thing?.asset_label" class="t-scan__card-number">{{
              card.lookup.thing.asset_label
            }}</span>
            <span v-if="card.lookup.state === 'loading'" class="t-scan__card-line"
              >Looking it up…</span
            >
            <span v-else-if="card.lookup.state === 'missing'" class="t-scan__card-line"
              >No thing has this label yet</span
            >
            <span v-else-if="card.lookup.state === 'elsewhere'" class="t-scan__card-line"
              >In another workspace: tap to open it there</span
            >
            <span v-else-if="card.lookup.state === 'failed'" class="t-scan__card-line"
              >Could not be looked up: tap to open</span
            >
            <span v-else-if="card.lookup.state === 'text'" class="t-scan__card-line"
              >Not a label: tap to search for it</span
            >
            <template v-else-if="card.lookup.state === 'found'">
              <span v-if="!card.lookup.inside?.length" class="t-scan__card-line"
                >Nothing inside</span
              >
              <ul v-else class="t-scan__inside" :aria-label="`Inside ${card.lookup.thing?.name}`">
                <li v-for="one in card.lookup.inside" :key="one.id">{{ one.name }}</li>
                <li v-if="moreInside(card.lookup) > 0" class="t-scan__more">
                  and {{ moreInside(card.lookup) }} more
                </li>
              </ul>
            </template>
          </button>
        </template>
      </CodeScanner>
      <p class="t-scan__hint">
        {{
          mode === 'open'
            ? 'Hold a label’s QR code in the square: its thing opens.'
            : 'Point at a box’s QR code to see what is inside it. Tap the card to open it.'
        }}
      </p>
      <form class="t-scan__typed" @submit.prevent="submitTyped">
        <TextInput
          v-model="typed"
          mono
          placeholder="Label number, e.g. 000-042"
          aria-label="Label number or text"
          autocomplete="off"
        />
        <Button type="submit" :disabled="!typed.trim()">Find</Button>
      </form>
    </div>
  </PageShell>
</template>

<style scoped>
.t-scan {
  display: grid;
  gap: 12px;
}
.t-scan__camera {
  height: min(68dvh, 620px);
}
@media (max-width: 767px) {
  .t-scan__camera {
    height: calc(100dvh - 260px);
    min-height: 300px;
  }
}
.t-scan__hint {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-scan__typed {
  display: flex;
  gap: 8px;
  max-width: 420px;
}
.t-scan__typed > :first-child {
  flex: 1 1 auto;
  min-width: 0;
}
.t-scan__typed > :last-child {
  flex: none;
}
/* A card under its code, centred on it, kept inside the picture's width. */
.t-scan__card {
  position: absolute;
  display: grid;
  gap: 3px;
  width: max-content;
  max-width: min(260px, 80%);
  padding: 10px 12px;
  border: 0;
  border-radius: 12px;
  background: rgb(255 255 255 / 0.94);
  box-shadow: 0 6px 24px rgb(0 0 0 / 0.35);
  color: #111;
  font: inherit;
  text-align: left;
  transform: translateX(-50%);
  cursor: pointer;
}
.t-scan__card-title {
  font-size: 15px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.t-scan__card-number {
  font-family: var(--inator-font-mono, ui-monospace, monospace);
  font-size: 12px;
  font-weight: 700;
}
.t-scan__card-line,
.t-scan__inside {
  color: #444;
  font-size: 13px;
}
.t-scan__inside {
  margin: 2px 0 0;
  padding-left: 16px;
}
.t-scan__more {
  list-style: none;
  margin-left: -16px;
  color: #666;
}
</style>
