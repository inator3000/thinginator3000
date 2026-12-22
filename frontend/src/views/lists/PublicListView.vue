<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import {
  AuthPageTemplate,
  Button,
  Card,
  CardContent,
  CardRows,
  EmptyState,
  Icon,
  Loading,
  Modal,
  PageHeader,
  PageShell,
  Row,
  ToneChip,
  InlineNotice,
  apiErrorCode,
} from '@inator3000/ui-kit/v2'
import { isApiError } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import type { PublicList, PublicReservation, PublicThing } from '../../api/contracts'
import RecoveryCode from '../../components/RecoveryCode.vue'
import ReserveBox from '../../components/ReserveBox.vue'
import RestoreCodeModal from '../../components/RestoreCodeModal.vue'
import {
  codeInFragment,
  ensureKey,
  forgetKey,
  keepKey,
  keyForScope,
  keyForToken,
  rememberScope,
  reservedText,
} from '../../lib/reservations'
import { formatMoney } from '../../lib/currency'
import ListDescription from '../../components/ListDescription.vue'
import LinkValue from '../../components/LinkValue.vue'
import ThingAvatar from '../../components/ThingAvatar.vue'
import ThingTileFace from '../../components/ThingTileFace.vue'
import { linkParts } from '../../lib/links'
import { useNamedTitle } from '../../lib/pageTitle'
import { STATUS_LABELS, STATUS_TONES } from '../../lib/things'
import '../../styles/things.css'

// A list's public link (/l/<token>): read without an account, outside the
// app's frame, with no way into the workspace. The page is never indexed and
// sends no referrer, from its own <meta> as well as the server's headers.
const route = useRoute()
const list = ref<PublicList | null>(null)
const loading = ref(true)
const gone = ref(false)
const DEAD_LINK = "This link doesn't work anymore"
const failure = ref('')
// The tab names the list, never more of it; "Shared list" until it is read.
useNamedTitle(() => (gone.value ? null : list.value?.name))

const META = { robots: 'noindex, nofollow', referrer: 'no-referrer' }
const added: HTMLMetaElement[] = []

const token = computed(() => String(route.params.token))
// This browser's key for the list (its recovery code), sent as X-Visitor-Key.
const key = ref<string | null>(null)
const notice = ref<{ tone: 'success' | 'warning' | 'error'; text: string } | null>(null)

function read(withKey: string | null) {
  return withKey
    ? api.publicList(token.value, { headers: { 'X-Visitor-Key': withKey } })
    : api.publicList(token.value)
}

// A key that holds nothing on the list any more is forgotten (and so not
// sent again): the next reservation makes a new one. A `mine` the server
// left unread (null) tells nothing, and a list cut short may hold it further on.
function holdsNothing(page: PublicList): boolean {
  return !page.truncated && page.things.length > 0 && page.things.every((thing) => thing.mine === 0)
}
function settleKey() {
  const page = list.value
  if (!page?.visitor_scope || !key.value) return
  if (holdsNothing(page)) {
    forgetKey(page.visitor_scope)
    key.value = null
  }
}

async function load(code: string | null) {
  loading.value = true
  try {
    key.value = keyForToken(token.value)
    let page = await read(key.value)
    if (page.visitor_scope) {
      rememberScope(token.value, page.visitor_scope)
      // A new link to a list this browser reserved on: its key still holds.
      const kept = keyForScope(page.visitor_scope)
      if (kept && kept !== key.value) {
        key.value = kept
        page = await read(kept)
      }
    }
    list.value = page
    settleKey()
    if (code) await restore(code, true)
  } catch (error) {
    if (isApiError(error) && error.status === 404) gone.value = true
    else if (isApiError(error) && error.status === 429)
      failure.value = 'Too many requests from here. Try again in a minute.'
    else failure.value = 'The list could not be loaded. Try again in a moment.'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  // A recovery link's code (#r=ABCD-EFGH-JK) is read once and taken out of
  // the address at once, so it stays out of the history and any copy of it.
  const code = codeInFragment(window.location.hash)
  if (/^#r=/.test(window.location.hash)) {
    window.history.replaceState(
      window.history.state,
      '',
      window.location.pathname + window.location.search,
    )
  }
  for (const [name, content] of Object.entries(META)) {
    const meta = document.createElement('meta')
    meta.name = name
    meta.content = content
    document.head.appendChild(meta)
    added.push(meta)
  }
  void load(code)
})
onBeforeUnmount(() => {
  for (const meta of added.splice(0)) meta.remove()
})

const count = computed(() => list.value?.things.length ?? 0)
const description = computed(() => {
  const things = `${count.value}${list.value?.truncated ? '+' : ''} ${count.value === 1 ? 'thing' : 'things'}`
  return list.value?.kind === 'dynamic' ? `${things} · updates by itself` : things
})
function price(thing: PublicThing): string {
  return thing.price ? formatMoney(thing.price.amount, thing.price.currency) : ''
}
// Each Thing's Link, where to buy it, only when it is an http(s) address: the
// server sends no other, and the page checks again rather than show one as text.
const buyable = computed(() => list.value?.things.map((thing) => !!linkParts(thing.link)) ?? [])
// A tile opens its Thing in a dialog: the photo, the name in full, the price
// and the way to the shop. Closing it puts the focus back on the tile. On a
// list that takes reservations a row opens the same dialog, where Reserve is,
// and leaves its shop link to the dialog's Buy (no link inside the row's
// button); a row on any other list only shows, with its link.
const opened = ref<number | null>(null)
const shown = computed(() => (opened.value === null ? null : list.value?.things[opened.value]))
const shownLink = computed(() => linkParts(shown.value?.link))

// Reservations: a static list's link that takes them, in `shown` or `surprise` mode.
const mode = computed(() => {
  const value = list.value?.reservations
  return value === 'shown' || value === 'surprise' ? value : null
})
const pageUrl = computed(() => `${window.location.origin}/l/${token.value}`)
const mineCount = computed(
  () => list.value?.things.reduce((sum, thing) => sum + ((thing.mine ?? 0) > 0 ? 1 : 0), 0) ?? 0,
)
// This browser holds reservations here, so its code is worth showing.
const mine = computed(() => !!key.value && mineCount.value > 0)
const reserveBusy = ref(false)
const reserveFailure = ref('')
// The code is shown open right after this browser's first reservation on the list.
const codeOpen = ref(false)
watch(opened, () => {
  reserveFailure.value = ''
  codeOpen.value = false
})

function tileLabel(thing: PublicThing): string {
  if (!mode.value) return ''
  if ((thing.mine ?? 0) > 0 && (thing.reserved ?? 0) >= (thing.wanted ?? 1))
    return 'Reserved by you'
  return reservedText(thing)
}

function patch(index: number, state: Partial<PublicReservation>) {
  const page = list.value
  const thing = page?.things[index]
  if (!page || !thing) return
  page.things[index] = { ...thing, ...state }
}

async function refresh(): Promise<boolean> {
  try {
    list.value = await read(key.value)
    return true
  } catch {
    // The page keeps what it showed; the next try says what went wrong.
    return false
  }
}

function reserveMessage(error: unknown): string {
  const code = apiErrorCode(error)
  if (code === 'reservation.full') return 'Someone else reserved this meanwhile.'
  if (code === 'reservation.limit')
    return "That's as many things on this list as one person can reserve."
  if (code === 'reservation.not_reservable') return "This can't be reserved anymore."
  if (isApiError(error) && error.status === 429)
    return 'Too many tries from here. Try again in a minute.'
  if (isApiError(error) && error.status === 404) return "This link doesn't work anymore."
  return 'That did not work. Try again in a moment.'
}

async function reserve(count: number, name: string) {
  const page = list.value
  const index = opened.value
  const thing = index === null ? undefined : page?.things[index]
  if (!page?.visitor_scope || !thing?.ref || index === null || reserveBusy.value) return
  // Whether this try makes the key, not what the page shows: a `mine` left
  // unread or a Thing past a cut-short list can hide what a kept key holds.
  const made = keyForScope(page.visitor_scope) === null
  const visitorKey = ensureKey(page.visitor_scope)
  key.value = visitorKey
  reserveBusy.value = true
  reserveFailure.value = ''
  try {
    patch(
      index,
      await api.reserve(token.value, thing.ref, visitorKey, { count, name: name || null }),
    )
    codeOpen.value = made
  } catch (error) {
    if (!isApiError(error) || error.status >= 500) {
      // No answer: it may have arrived, so the key that can take it back is
      // kept, and the list read again says whether it did.
      const again = await refresh()
      const at = list.value?.things.findIndex((one) => one.ref === thing.ref) ?? -1
      if (again && opened.value === index) opened.value = at < 0 ? null : at
      if (again && list.value?.things[at]?.mine === count) codeOpen.value = made
      else
        reserveFailure.value = again
          ? reserveMessage(error)
          : 'No answer came back, so it may be reserved by you already. Open this page again in a moment to see.'
      return
    }
    // Refused: a key made for this try holds nothing, so it is not kept.
    if (made) {
      forgetKey(page.visitor_scope)
      key.value = null
    }
    reserveFailure.value = reserveMessage(error)
    const code = apiErrorCode(error)
    if (code === 'reservation.full' || code === 'reservation.not_reservable') await refresh()
  } finally {
    reserveBusy.value = false
  }
}

async function undo() {
  const page = list.value
  const index = opened.value
  const thing = index === null ? undefined : page?.things[index]
  if (!thing?.ref || !key.value || index === null || reserveBusy.value) return
  reserveBusy.value = true
  reserveFailure.value = ''
  try {
    await api.unreserve(token.value, thing.ref, key.value)
    patch(index, { mine: 0, reserved: Math.max((thing.reserved ?? 0) - (thing.mine ?? 0), 0) })
    codeOpen.value = false
    settleKey()
  } catch (error) {
    reserveFailure.value = reserveMessage(error)
  } finally {
    reserveBusy.value = false
  }
}

// "I reserved something": a code from another browser, typed or in a link.
const restoring = ref(false)
const restoreOpen = ref(false)
const restoreFailure = ref('')
const codeShown = ref(false)

async function restore(code: string, fromLink: boolean) {
  const page = list.value
  if (!page?.visitor_scope) {
    if (fromLink) notice.value = { tone: 'warning', text: 'This list takes no reservations now.' }
    return
  }
  // A kept key is given up for another code only when the page proves it holds nothing.
  const kept = key.value ?? keyForScope(page.visitor_scope)
  if (kept && kept !== code && !holdsNothing(page)) {
    notice.value = {
      tone: 'warning',
      text: 'This browser may still hold reservations of its own on this list, so the code was not used.',
    }
    return
  }
  restoring.value = true
  restoreFailure.value = ''
  try {
    list.value = await api.restoreReservations(token.value, code)
    keepKey(page.visitor_scope, code)
    key.value = code
    restoreOpen.value = false
    notice.value = {
      tone: 'success',
      text: 'Your reservations on this list are back in this browser.',
    }
  } catch (error) {
    const message =
      isApiError(error) && error.status === 404
        ? 'No reservations for this code on this list.'
        : isApiError(error) && error.status === 429
          ? 'Too many codes tried on this list. Try again in a minute.'
          : 'The code could not be checked. Try again in a moment.'
    if (fromLink) notice.value = { tone: 'error', text: message }
    else restoreFailure.value = message
  } finally {
    restoring.value = false
  }
}
</script>

<template>
  <!-- A list it cannot show: what a stranger sees, so it says whose link it
       was (the product's name, as on the sign-in page), in the middle of the
       screen, with the way on to the product. -->
  <main v-if="!loading && !list">
    <AuthPageTemplate
      logo-name="Thing"
      eyebrow="shared list"
      :title="gone ? DEAD_LINK : 'Something went wrong'"
      :description="gone ? 'It was turned off or replaced by a new one. Ask whoever sent it for a new link.' : failure"
    >
      <template #footer>
        <RouterLink to="/">Go to Thinginator3000</RouterLink>
      </template>
    </AuthPageTemplate>
  </main>
  <div v-else class="p-public">
    <PageShell>
      <Loading v-if="loading" label="Loading the list…" />
      <template v-else-if="list">
        <PageHeader eyebrow="Shared list" :title="list.name" :description="description" />
        <ListDescription :text="list.description" :storage-key="`public.${token}`" />
        <InlineNotice v-if="notice" :tone="notice.tone">{{ notice.text }}</InlineNotice>
        <Card v-if="!list.things.length">
          <EmptyState title="Nothing here yet" description="The list is empty for now." />
        </Card>
        <!-- As on the list page: the things in one card, the reserve hint its top row. -->
        <Card v-else>
          <div v-if="mode" class="p-card-bar">
            <span class="p-card-bar__text" :class="{ 't-muted': !mine }">
              <template v-if="mine">
                You reserved {{ mineCount === 1 ? 'one thing' : `${mineCount} things` }} here.
              </template>
              <template v-else>Open a thing to reserve it.</template>
            </span>
            <Button
              variant="quiet"
              size="small"
              @click="mine ? (codeShown = true) : (restoreOpen = true)"
            >
              <template #icon><Icon name="token" /></template>
              {{ mine ? 'My code' : 'Enter code' }}
            </Button>
          </div>
          <CardContent v-if="list.view === 'cards'">
            <div class="t-tiles p-faces">
              <ThingTileFace
                v-for="(thing, index) in list.things"
                :key="index"
                as="button"
                type="button"
                aria-haspopup="dialog"
                :name="thing.name"
                :photo="thing.photo_url"
                :status="thing.status"
                :note="thing.note ?? ''"
                :badge="tileLabel(thing)"
                @click="opened = index"
              >
                <template #meta>
                  <span class="t-mono t-tile__meta p-tile-price">{{ price(thing) }}</span>
                </template>
              </ThingTileFace>
            </div>
          </CardContent>
          <CardRows v-else>
            <Row
              v-for="(thing, index) in list.things"
              :key="index"
              :interactive="!!mode"
              @activate="opened = index"
            >
              <template #leading>
                <span class="p-thumb">
                  <img v-if="thing.photo_url" :src="thing.photo_url" alt="" loading="lazy">
                  <Icon v-else name="inventory" :size="18" class="t-dim" />
                </span>
              </template>
              <span class="t-line t-strong">{{ thing.name }}</span>
              <span v-if="thing.note" class="t-meta"
                ><span class="t-line">{{ thing.note }}</span></span
              >
              <LinkValue
                v-if="!mode && buyable[index] && thing.link"
                class="p-buy"
                :url="thing.link"
                nofollow
                ><template #label>Where to buy</template></LinkValue
              >
              <template #trailing>
                <span v-if="price(thing)" class="p-price">{{ price(thing) }}</span>
                <ToneChip v-if="tileLabel(thing)" tone="info" compact>{{
                  tileLabel(thing)
                }}</ToneChip>
                <ToneChip :tone="STATUS_TONES[thing.status]" compact>
                  {{ STATUS_LABELS[thing.status] }}
                </ToneChip>
              </template>
            </Row>
          </CardRows>
        </Card>
        <p v-if="list.truncated" class="p-more t-muted">The list holds more than a link shows.</p>
        <Modal
          :show="!!shown"
          size="default"
          :aria-labelledby="shown ? 'p-thing-name' : undefined"
          @update:show="(value: boolean) => !value && (opened = null)"
        >
          <div v-if="shown" class="p-thing">
            <div class="p-thing__photo">
              <img
                v-if="shown.photo_large_url ?? shown.photo_url"
                :src="shown.photo_large_url ?? shown.photo_url ?? ''"
                alt=""
              >
              <ThingAvatar v-else :name="shown.name" :size="96" />
            </div>
            <div class="p-thing__details">
              <h2 id="p-thing-name" class="p-thing__name">{{ shown.name }}</h2>
              <span>
                <ToneChip :tone="STATUS_TONES[shown.status]" compact>
                  {{ STATUS_LABELS[shown.status] }}
                </ToneChip>
              </span>
              <span v-if="price(shown)" class="p-thing__price">{{ price(shown) }}</span>
              <p v-if="shown.note" class="p-thing__note">{{ shown.note }}</p>
              <!-- The Thing's actions: Buy at its shop, and Reserve on a list that takes it. -->
              <div v-if="shownLink" class="p-thing__actions">
                <Button
                  variant="primary"
                  size="large"
                  :href="shownLink.href"
                  new-tab
                  nofollow
                  class="p-thing__buy"
                  >Buy at {{ shownLink.site }} <span aria-hidden="true">↗</span
                  ><span class="p-sr"> (opens in a new tab)</span></Button
                >
              </div>
              <ReserveBox
                v-if="mode && shown.ref && (shown.reservable || (shown.reserved ?? 0) > 0)"
                :thing="shown"
                :mode="mode"
                :busy="reserveBusy"
                :failure="reserveFailure"
                :code="key"
                :code-open="codeOpen"
                :page-url="pageUrl"
                @reserve="reserve"
                @undo="undo"
              />
            </div>
          </div>
        </Modal>
        <Modal v-model:show="codeShown" title="Your code for this list" size="compact">
          <RecoveryCode v-if="key" :code="key" :page-url="pageUrl" />
        </Modal>
        <RestoreCodeModal
          v-model:show="restoreOpen"
          :busy="restoring"
          :failure="restoreFailure"
          @restore="(code: string) => restore(code, false)"
        />
      </template>
    </PageShell>
  </div>
</template>

<style scoped>
.p-public {
  max-width: 880px;
  margin: 0 auto;
  min-height: 100dvh;
}
/* The app's photo frames (ThingThumb, ThingTile): the kit's inset surface,
   the whole photo a little way in from the edge, never cropped. */
.p-thumb {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  padding: 3px;
  border-radius: 8px;
  overflow: hidden;
  background: var(--color-surface-inset);
}
.p-thumb img {
  width: 100%;
  height: 100%;
  border-radius: 3px;
  object-fit: contain;
  object-position: center;
}
.p-price {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.p-buy {
  position: relative;
  font-size: 13px;
}
/* A line of text in its row: the link's press area reaches 27px tall. */
.p-buy::after {
  content: '';
  position: absolute;
  inset: -4px 0;
}
/* The public page's tiles: the app's face, the price in the text colour. */
.p-faces .p-tile-price {
  color: var(--color-text);
}
.p-thing {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}
.p-thing__photo {
  display: flex;
  align-items: center;
  justify-content: center;
  aspect-ratio: 1;
  padding: 8px;
  border-radius: 12px;
  background: var(--color-surface-inset);
}
.p-thing__photo img {
  width: 100%;
  height: 100%;
  border-radius: 6px;
  object-fit: contain;
}
.p-thing__details {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
}
.p-thing__name {
  margin: 0;
  color: var(--color-text-strong);
  font-size: 22px;
  font-weight: 800;
  line-height: 1.25;
  overflow-wrap: anywhere;
}
.p-thing__price {
  color: var(--color-text-strong);
  font-size: 24px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.p-thing__note {
  margin: 0;
  color: var(--color-text);
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.p-thing__actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-self: stretch;
  margin-top: 6px;
}
.p-thing__buy {
  width: 100%;
}
@media (max-width: 640px) {
  .p-thing {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  /* A sheet keeps the price and the shop's button in view under the photo. */
  .p-thing__photo {
    aspect-ratio: auto;
    height: min(26dvh, 220px);
  }
}
.p-sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
.p-more {
  text-align: center;
  margin: 0;
}
/* The hint and the code sit as the card's top row, one line high whether
   or not this browser holds reservations here, so nothing below moves. */
.p-card-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  /* The button's label ends on the inset, like the things under it: the
     small quiet button brings 9px of its own (8px padding, 1px border). */
  padding: 12px calc(var(--ik-card-inset, 16px) - 9px) 0 var(--ik-card-inset, 16px);
  font-size: 14px;
}
.p-card-bar__text {
  min-width: 0;
}
.p-card-bar > :last-child {
  flex: none;
}
</style>
