<script setup lang="ts">
import { computed } from 'vue'
import { ComboBox, DateInput, Field, FormGrid, FormSection, TextInput } from '@inator/ui-kit/v2'
import { clearedText } from '../lib/builtin'
import { orderedBlock } from '../lib/builtinFields'
import { api } from '../api/client'
import { linkDomain, siteName } from '../lib/links'
import type { CurrencyChoice } from '../lib/currency'
import type { ThingDraft } from '../lib/thingForm'
import { filledCount, type BlockField } from '../lib/thingFormBlocks'
import { warrantyChoices } from '../lib/warranty'
import ClassFieldInput from './ClassFieldInput.vue'

// The Thing form's Purchase & warranty block; it fills the form's draft and
// field values, and names a currency picked by hand.
const props = defineProps<{
  draft: ThingDraft
  values: Record<string, string>
  /** The workspace's custom fields of Purchase & warranty. */
  fields: BlockField[]
  /** Its fields in the workspace's order, built-in by column, custom by id. */
  order?: string[]
  /** Its custom fields' errors by field id. */
  fieldErrors: Record<string, string>
  shows: (column: string) => boolean
  errors: { price?: string; currency?: string; link?: string }
  currencyChoices: CurrencyChoice[]
  removed: boolean
  lit: boolean
}>()
const emit = defineEmits<{ remove: []; undo: []; currency: [value: string | number | null] }>()

// From the day it was bought, a day the form may leave out: then from today.
const warranty = computed(() =>
  warrantyChoices(props.shows('purchased_at') ? props.draft.purchased_at : null),
)

// A link typed or pasted names the shop while Shop is empty or still the name
// this form put there, never over one typed or saved, and only while Shop is
// shown (a hidden one is not sent): the Shop this workspace's Things on that
// site name most often, else the site's own name (s.click.aliexpress.com →
// Aliexpress) at once, until the workspace answers.
let filled: { draft: ThingDraft; shop: string } | null = null
let asked = 0
const recorded = new Map<string, Promise<string | null>>()

function ours() {
  const vendor = props.draft.vendor.trim()
  return !vendor || (filled?.draft === props.draft && vendor === filled.shop)
}

function fill(shop: string) {
  props.draft.vendor = shop
  filled = { draft: props.draft, shop }
}

/** The workspace's Shop for a site, asked once per site while the form is open. */
function recordedShop(domain: string) {
  if (!recorded.has(domain)) {
    recorded.set(
      domain,
      api.shopSuggestion(domain).then(
        (answer) => answer.shop,
        () => null,
      ),
    )
  }
  return recorded.get(domain) as Promise<string | null>
}

async function setLink(link: string) {
  props.draft.link = link
  if (!props.shows('vendor') || !ours()) return
  const draft = props.draft
  const turn = ++asked
  // Still the latest link, on the same thing, and Shop still the form's.
  const current = () => turn === asked && draft === props.draft && ours()
  const domain = await linkDomain(link)
  if (!current()) return
  fill(domain ? (siteName(domain) ?? '') : '')
  if (!domain) return
  const shop = await recordedShop(domain)
  if (shop && current()) fill(shop)
}

// The block's fields as the workspace orders them, built-in and custom mixed,
// two to a row (one on a phone) in that order: by default Bought on | Warranty
// until, Shop | Link, Price | Currency. The price takes a row of its own with
// its currency (its `span` in the spec), so the two never part.
const entries = computed(() => orderedBlock('purchase', props.fields, props.order))

const cleared = computed(() =>
  clearedText(props.draft, 'purchase', filledCount(props.fields, props.values)),
)
</script>

<template>
  <FormSection
    name="purchase"
    title="Purchase & warranty"
    :lit="lit"
    :removed="removed"
    :cleared="cleared"
    remove-label="Remove from this thing"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <FormGrid>
      <template
        v-for="entry in entries"
        :key="entry.kind === 'custom' ? entry.field.id : entry.field.column"
      >
        <ClassFieldInput
          v-if="entry.kind === 'custom'"
          v-model="values[entry.field.id]"
          :field="entry.field"
          :error="fieldErrors[entry.field.id]"
        />
        <Field
          v-else-if="entry.field.column === 'purchased_at' && shows('purchased_at')"
          label="Bought on"
          optional
          data-focus="purchased_at"
        >
          <DateInput v-model="draft.purchased_at" clearable placeholder="Pick a date" />
        </Field>
        <Field
          v-else-if="entry.field.column === 'warranty_until' && shows('warranty_until')"
          label="Warranty until"
          optional
          data-focus="warranty_until"
        >
          <DateInput v-model="draft.warranty_until" clearable placeholder="Pick a date" />
          <span class="t-warranty-chips">
            <!-- Neutral chips, not buttons in a frame: a quick pick beside the date.
                 The kit has no chip that is a control (its ToneChip is a label). -->
            <button
              v-for="choice in warranty.choices"
              :key="choice.years"
              type="button"
              class="t-warranty-chip"
              :aria-label="`${choice.label}: warranty for ${choice.years} ${choice.years === 1 ? 'year' : 'years'}`"
              :aria-pressed="draft.warranty_until === choice.until"
              @click="draft.warranty_until = choice.until"
            >
              {{ choice.label }}
            </button>
            <span v-if="warranty.fromToday" class="t-warranty-chips__hint">{{
              shows('purchased_at') ? 'counted from today: no Bought on date' : 'counted from today'
            }}</span>
          </span>
        </Field>
        <Field
          v-else-if="entry.field.column === 'vendor' && shows('vendor')"
          label="Shop"
          optional
          data-focus="vendor"
        >
          <TextInput v-model="draft.vendor" maxlength="200" placeholder="Where you bought it" />
        </Field>
        <Field
          v-else-if="entry.field.column === 'link' && shows('link')"
          label="Link"
          optional
          :error="errors.link"
          data-focus="link"
        >
          <TextInput
            :model-value="draft.link"
            type="url"
            inputmode="url"
            maxlength="2000"
            placeholder="https://… where you bought it online"
            @update:model-value="setLink"
          />
        </Field>
        <div
          v-else-if="entry.field.column === 'price'"
          class="t-form-row"
          :class="`t-form-row--${entry.field.span}`"
        >
          <Field label="Price" optional :error="errors.price" data-focus="price">
            <TextInput v-model="draft.price" inputmode="decimal" placeholder="0.00" />
          </Field>
          <Field label="Currency" :error="errors.currency">
            <!-- Some 170 codes: a list to search through by code, symbol or name. -->
            <ComboBox
              :model-value="draft.currency"
              :options="currencyChoices"
              filterable
              aria-label="Currency"
              @update:model-value="(value) => emit('currency', Array.isArray(value) ? null : value)"
            />
          </Field>
        </div>
      </template>
    </FormGrid>
  </FormSection>
</template>

<style scoped>
/* A field that takes both columns of the grid (the spec's span 2): its parts
   side by side as the grid's own two columns, one under the other on a phone. */
.t-form-row--2 {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  min-width: 0;
}
@media (width <= 480px) {
  .t-form-row--2 {
    grid-template-columns: minmax(0, 1fr);
  }
}
.t-warranty-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.t-warranty-chip {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 10px;
  border: 0;
  border-radius: 999px;
  background: color-mix(in srgb, var(--color-text-strong) 8%, transparent);
  color: var(--color-text);
  font: inherit;
  font-family: var(--ik-font-mono, inherit);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    background-color 0.12s ease,
    color 0.12s ease;
}
@media (hover: hover) and (pointer: fine) {
  .t-warranty-chip:hover {
    background: color-mix(in srgb, var(--color-text-strong) 14%, transparent);
    color: var(--color-text-strong);
  }
}
.t-warranty-chip:active {
  background: color-mix(in srgb, var(--color-text-strong) 18%, transparent);
}
.t-warranty-chip:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
/* The date it set: the chip in the brand's tint. */
.t-warranty-chip[aria-pressed='true'] {
  background: color-mix(in srgb, var(--color-brand) 18%, transparent);
  color: var(--color-brand);
}
@media (prefers-reduced-motion: reduce) {
  .t-warranty-chip {
    transition: none;
  }
}
.t-warranty-chips__hint {
  color: var(--color-text-muted);
  font-size: var(--inator-font-caption);
}
</style>
