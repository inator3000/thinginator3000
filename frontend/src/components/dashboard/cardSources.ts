import { computed, ref } from 'vue'
import { api } from '../../api/client'
import type { ThingList } from '../../api/contracts'
import { builtinSections, type QueryVocabulary } from '../../lib/thingQuery'
import { classFieldColumns } from '../../lib/thingTable'

export const PRICE = 'price'

/** A dynamic list without filters beside its search is its search; any other is named. */
export function listQuery(one: ThingList): string {
  if (one.kind === 'dynamic' && !one.status && !one.place_id && !one.tag) return one.q
  return `list:"${one.name.replaceAll('\\', '\\\\').replaceAll('"', '\\"')}"`
}

/**
 * What a card's dialog offers: the lists to start from, the price and the
 * classes' number fields to add up, and what the search box suggests.
 * `load` throws when they could not be read.
 */
export function useCardSources() {
  const lists = ref<ThingList[]>([])
  const fields = ref<{ value: string; label: string; unit: string | null }[]>([])
  const vocabulary = ref<QueryVocabulary>({ classes: [], tags: [], places: [] })
  const fieldOptions = computed(() => [
    { value: PRICE, label: 'Price' },
    ...fields.value.map((one) => ({
      value: one.value,
      label: one.unit ? `${one.label} (${one.unit})` : one.label,
    })),
  ])

  async function load() {
    const [found, classes, tags, tree, builtins] = await Promise.all([
      api.lists(),
      api.classes(),
      api.tags(),
      api.placeTree(),
      api.builtinClasses().catch(() => null),
    ])
    lists.value = found.items
    fields.value = [...classFieldColumns(classes.items)]
      .filter(([, info]) => info.number)
      .map(([key, info]) => ({
        value: key,
        label: `${info.className} · ${info.label}`,
        unit: info.unit,
      }))
    vocabulary.value = {
      classes: classes.items.map((item) => ({ name: item.name, fields: item.fields })),
      tags: tags.map((item) => item.name),
      places: [...new Set(tree.items.map((item) => item.name))],
      lists: found.items.map((item) => item.name),
      sections: builtins ? builtinSections(builtins.items) : {},
    }
  }

  return { lists, fields, vocabulary, fieldOptions, load }
}
