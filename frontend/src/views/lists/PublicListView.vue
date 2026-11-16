<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import {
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
} from '@inator/ui-kit/v2'
import { isApiError } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { PublicList, PublicThing } from '../../api/contracts'
import { formatMoney } from '../../lib/currency'
import LinkedText from '../../components/LinkedText.vue'
import LinkValue from '../../components/LinkValue.vue'
import ThingAvatar from '../../components/ThingAvatar.vue'
import ThingTileFace from '../../components/ThingTileFace.vue'
import { linkParts } from '../../lib/links'
import { STATUS_LABELS, STATUS_TONES } from '../../lib/things'
import '../../styles/things.css'

// A list's public link (/l/<token>): read without an account, outside the
// app's frame, with no way into the workspace. The page is never indexed and
// sends no referrer, from its own <meta> as well as the server's headers.
const route = useRoute()
const list = ref<PublicList | null>(null)
const loading = ref(true)
const gone = ref(false)
const failure = ref('')

const META = { robots: 'noindex, nofollow', referrer: 'no-referrer' }
const added: HTMLMetaElement[] = []

async function load() {
  loading.value = true
  try {
    list.value = await api.publicList(String(route.params.token))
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
  for (const [name, content] of Object.entries(META)) {
    const meta = document.createElement('meta')
    meta.name = name
    meta.content = content
    document.head.appendChild(meta)
    added.push(meta)
  }
  void load()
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
const REL = 'noopener noreferrer nofollow'
// A tile opens its Thing in a dialog: the photo, the name in full, the price
// and the way to the shop. Closing it puts the focus back on the tile.
const opened = ref<number | null>(null)
const shown = computed(() => (opened.value === null ? null : list.value?.things[opened.value]))
const shownLink = computed(() => linkParts(shown.value?.link))
</script>

<template>
  <div class="p-public">
    <PageShell>
      <Loading v-if="loading" label="Loading the list…" />
      <Card v-else-if="gone">
        <EmptyState
          title="This link doesn't work any more"
          description="It was turned off or replaced by a new one. Ask whoever sent it for a new link."
        />
      </Card>
      <Card v-else-if="!list">
        <EmptyState title="Something went wrong" :description="failure" />
      </Card>
      <template v-else>
        <PageHeader eyebrow="Shared list" :title="list.name" :description="description" />
        <Card v-if="list.description">
          <CardContent><LinkedText :text="list.description" /></CardContent>
        </Card>
        <Card v-if="!list.things.length">
          <EmptyState title="Nothing here yet" description="The list is empty for now." />
        </Card>
        <div v-else-if="list.view === 'cards'" class="t-tiles p-faces">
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
            @click="opened = index"
          >
            <template #meta>
              <span class="t-mono t-tile__meta p-tile-price">{{ price(thing) }}</span>
            </template>
          </ThingTileFace>
        </div>
        <Card v-else>
          <CardRows>
            <Row v-for="(thing, index) in list.things" :key="index" :interactive="false">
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
                v-if="buyable[index] && thing.link"
                class="p-buy"
                :url="thing.link"
                nofollow
                ><template #label>Where to buy</template></LinkValue
              >
              <template #trailing>
                <span v-if="price(thing)" class="p-price">{{ price(thing) }}</span>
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
              <img v-if="shown.photo_url" :src="shown.photo_url" alt="">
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
              <div v-if="shownLink" class="p-thing__actions">
                <a
                  class="ik-button ik-button--primary ik-button--large p-thing__buy"
                  :href="shownLink.href"
                  target="_blank"
                  :rel="REL"
                  ><span class="ik-button__label">Buy at {{ shownLink.site }}</span
                  ><span aria-hidden="true">↗</span
                  ><span class="p-sr"> (opens in a new tab)</span></a
                >
              </div>
            </div>
          </div>
        </Modal>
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
  font-size: 13px;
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
/* The dialog's actions: Buy now; a Reserve beside it later. */
.p-thing__actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-self: stretch;
  margin-top: 8px;
}
.p-thing__buy {
  width: 100%;
}
.p-thing__buy .ik-button__label {
  overflow: hidden;
  text-overflow: ellipsis;
}
@media (max-width: 640px) {
  .p-thing {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  /* A sheet keeps the price and the shop's button in view under the photo. */
  .p-thing__photo {
    aspect-ratio: auto;
    height: min(24dvh, 200px);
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
</style>
