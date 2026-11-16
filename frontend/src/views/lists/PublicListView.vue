<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import {
  Card,
  CardRows,
  EmptyState,
  Icon,
  Loading,
  PageHeader,
  PageShell,
  Row,
  ToneChip,
} from '@inator/ui-kit/v2'
import { isApiError } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { PublicList, PublicThing } from '../../api/contracts'
import { formatMoney } from '../../lib/currency'
import { linkParts } from '../../lib/links'
import { STATUS_LABELS, STATUS_TONES } from '../../lib/things'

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
// The Thing's Link, where to buy it: the server sends only an http(s) one, and
// the page checks again. A new tab, no referrer, and no endorsement for a search engine.
function buy(thing: PublicThing) {
  return linkParts(thing.link)
}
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
        <Card v-if="!list.things.length">
          <EmptyState title="Nothing here yet" description="The list is empty for now." />
        </Card>
        <div v-else-if="list.view === 'cards'" class="p-tiles">
          <Card v-for="(thing, index) in list.things" :key="index" class="p-tile">
            <div class="p-tile__photo">
              <img v-if="thing.photo_url" :src="thing.photo_url" alt="" loading="lazy">
              <Icon v-else name="inventory" :size="28" class="t-dim" />
            </div>
            <div class="p-tile__body">
              <span class="t-line t-strong">{{ thing.name }}</span>
              <span v-if="thing.note" class="t-meta"
                ><span class="t-line">{{ thing.note }}</span></span
              >
              <a
                v-if="buy(thing)"
                class="p-buy"
                :href="buy(thing)?.href"
                target="_blank"
                rel="noopener noreferrer nofollow"
                :title="thing.link ?? undefined"
                ><span>Where to buy</span
                ><span class="p-buy__site t-line">{{ buy(thing)?.site }}</span
                ><Icon label="opens in a new tab"
                  ><svg
                    viewBox="0 0 16 16"
                    stroke="currentColor"
                    stroke-width="1.8"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <path d="M5 11 11 5M6 5h5v5" fill="none" /></svg
                  ></Icon
                ></a
              >
              <span class="p-tile__foot">
                <ToneChip :tone="STATUS_TONES[thing.status]" compact>
                  {{ STATUS_LABELS[thing.status] }}
                </ToneChip>
                <span v-if="price(thing)" class="p-price">{{ price(thing) }}</span>
              </span>
            </div>
          </Card>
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
              <a
                v-if="buy(thing)"
                class="p-buy"
                :href="buy(thing)?.href"
                target="_blank"
                rel="noopener noreferrer nofollow"
                :title="thing.link ?? undefined"
                ><span>Where to buy</span
                ><span class="p-buy__site t-line">{{ buy(thing)?.site }}</span
                ><Icon label="opens in a new tab"
                  ><svg
                    viewBox="0 0 16 16"
                    stroke="currentColor"
                    stroke-width="1.8"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <path d="M5 11 11 5M6 5h5v5" fill="none" /></svg
                  ></Icon
                ></a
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
.p-thumb img,
.p-tile__photo img {
  width: 100%;
  height: 100%;
  border-radius: 3px;
  object-fit: contain;
  object-position: center;
}
.p-tiles {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 16px;
}
.p-tile {
  overflow: hidden;
}
.p-tile__photo {
  display: flex;
  align-items: center;
  justify-content: center;
  aspect-ratio: 4 / 3;
  padding: 6px;
  background: var(--color-surface-inset);
}
.p-tile__body {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px 14px;
  min-width: 0;
}
.p-tile__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 4px;
}
.p-price {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.p-buy {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 100%;
  min-width: 0;
  color: var(--color-brand);
  font-size: 13px;
  text-decoration: none;
}
.p-buy > span:first-child {
  flex-shrink: 0;
  white-space: nowrap;
}
.p-buy:hover > span:first-child {
  text-decoration: underline;
}
.p-buy__site {
  min-width: 0;
  color: var(--color-text-muted);
}
.p-buy__site::before {
  content: '· ';
}
.p-more {
  text-align: center;
  margin: 0;
}
</style>
