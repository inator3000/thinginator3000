// How the Things list is sorted: the query's `sort:` terms, which the toolbar's
// two controls show and write, as the filters do theirs (docs/reference/query-language.md).
import { ComboBox, FilterToolbar, SelectChip, SortDirectionButton } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  lists: vi.fn(),
  // The workspace's default search, as a workspace starts with it.
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })),
  listThings: vi.fn(),
  listChildren: vi.fn(async () => ({ parents: [] })),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { thingTotal } from '../../src/lib/things'
import { workspaceStore } from '../../src/api/client'
import { useSettingsStore } from '../../src/stores/settings'
import ThingsView from '../../src/views/things/ThingsView.vue'

const thing = (
  name: string,
  price: string | null,
  quantity = 1,
  currency: string | null = 'EUR',
  warranty: string | null = null,
  bought: string | null = null,
) => ({
  id: `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`,
  parent_id: null,
  name,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity,
  manufacturer: null,
  model: null,
  purchased_at: bought,
  price,
  currency: price === null ? null : currency,
  warranty_until: warranty,
  tags: [],
  path: [],
  children_count: price === null ? 3 : 0,
  inside_count: price === null ? 3 : 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  fields: {},
})

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  api.listThings.mockResolvedValue({
    items: [thing('batteries', '420.00', 3, 'UAH', '2027-03-01'), thing('box', null)],
    next_cursor: null,
    has_more: false,
    total: 2,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue(builtins([]))
})

/** The workspace's built-in classes, hiding `hidden` of the purchase block's fields. */
function builtins(hidden: string[]) {
  const field = (key: string) => ({
    key,
    name: key,
    type: 'text',
    hideable: key !== 'price',
    hidden: hidden.includes(key),
  })
  return {
    items: [
      {
        key: 'purchase',
        name: 'Purchase & warranty',
        fields: ['purchased_at', 'price', 'vendor', 'warranty_until'].map(field),
        custom_fields: [],
        things_count: 0,
      },
    ],
  }
}

afterEach(() => {
  vi.restoreAllMocks()
  api.listThings.mockReset()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(url = '/things') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: ThingsView }],
  })
  // Somewhere to go Back to.
  await router.push('/dashboard')
  await router.push(url)
  wrapper = mount(
    {
      template: '<router-view />',
    },
    { global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return { router, view: wrapper }
}

// The page's list as last asked for: not what an open node of its tree holds.
const listAsked = () =>
  api.listThings.mock.calls.map((call) => call[0]).filter((query) => !query?.parent_id)
const lastAsked = () => listAsked().at(-1)
// A filter writes the query, which searches once typing stops.
const settled = async () => {
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}

function pickField(view: NonNullable<typeof wrapper>, field: string) {
  view.findComponent(SelectChip).vm.$emit('update:modelValue', field)
  return flushPromises()
}

function pickDirection(view: NonNullable<typeof wrapper>, direction: string) {
  view.findComponent(SortDirectionButton).vm.$emit('update:modelValue', direction)
  return flushPromises()
}

const box = () =>
  (wrapper?.element as Element).querySelector<HTMLInputElement>('input[aria-label="Search things"]')
async function type(text: string) {
  const input = box() as HTMLInputElement
  input.value = text
  input.dispatchEvent(new Event('input'))
  await settled()
}
const menu = (view: NonNullable<typeof wrapper>) => view.findComponent(SelectChip)
const arrow = (view: NonNullable<typeof wrapper>) => view.findComponent(SortDirectionButton)
// The term a Custom sort names in the chip's name ("Sort by (sort:price): Custom"),
// if it names one; nothing more stands in the row for it (no tip beside the chip).
const tipTerm = (view: NonNullable<typeof wrapper>) => {
  const row = view.element.querySelector('.t-sort')
  // The pill's glyph, chip, hairline and arrow: no tip among them.
  expect(row?.children).toHaveLength(4)
  expect(row?.querySelector('.ik-info-tip')).toBeNull()
  const name = row?.querySelector('.ik-select-chip__button')?.getAttribute('aria-label') ?? ''
  const term = /^Sort by \((.+)\): Custom$/.exec(name)?.[1]
  // The title is the pill's: a pointer over the sort reads what Custom stands for.
  expect(row?.getAttribute('title') ?? undefined).toBe(term ? `Custom sort: ${term}` : undefined)
  return term
}

describe('sorting the Things list', () => {
  it('starts by name, A to Z, with the box and the address empty', async () => {
    const { router, view } = await open()
    expect(lastAsked()).toMatchObject({
      q: 'status:owned -is:place',
      sort: 'name',
      direction: 'asc',
    })
    expect(box()?.value).toBe('')
    expect(menu(view).props('modelValue')).toBe('name')
    expect(arrow(view).props('modelValue')).toBe('asc')
    expect(router.currentRoute.value.query).toEqual({})
  })

  it('picking a field writes its sort: term in the box, at its natural direction', async () => {
    const { router, view } = await open()

    await pickField(view, 'price')
    await settled()
    expect(box()?.value).toBe('sort:price:desc')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place sort:price:desc' })
    expect(router.currentRoute.value.query).toEqual({ q: 'sort:price:desc', default: '1' })
    expect(arrow(view).props('modelValue')).toBe('desc')

    await pickField(view, 'added')
    await settled()
    expect(box()?.value).toBe('sort:added:desc')

    // The order the page has with nothing typed: the box says nothing of it.
    await pickField(view, 'name')
    await settled()
    expect(box()?.value).toBe('')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place' })
    expect(router.currentRoute.value.query).toEqual({})
  })

  it('the arrow writes the direction into the term, for names too', async () => {
    const { view } = await open()
    await type('lamp sort:price:desc')

    await pickDirection(view, 'asc')
    await settled()
    expect(box()?.value).toBe('lamp sort:price')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place lamp sort:price' })

    await pickField(view, 'name')
    await pickDirection(view, 'desc')
    await settled()
    expect(box()?.value).toBe('lamp sort:name:desc')
    await pickDirection(view, 'asc')
    await settled()
    expect(box()?.value).toBe('lamp')
  })

  it('the sort is the query: the next visit opens on the default order', async () => {
    const first = await open()
    await pickField(first.view, 'price')
    await settled()
    first.view.unmount()
    wrapper = undefined

    const { view } = await open()
    expect(box()?.value).toBe('')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place' })
    expect(menu(view).props('modelValue')).toBe('name')
  })

  it('leaving for a Thing keeps its own address', async () => {
    const { router, view } = await open()
    await pickField(view, 'price')
    await settled()

    await router.push('/things/019f')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/things/019f')
  })

  it.each([
    ['/things?sort=added&direction=asc', 'sort:added'],
    ['/things?sort=price', 'sort:price:desc'],
    ['/things?sort=price&direction=sideways', 'sort:price:desc'],
    ['/things?sort=maker&direction=desc', 'sort:maker:desc'],
    ['/things?sort=name&direction=asc', ''],
    ['/things?sort=weight&direction=sideways', ''],
  ])('an address from before sort: (%s) opens with the term in the box', async (url, term) => {
    const { router, view } = await open(url)
    expect(box()?.value).toBe(term)
    expect(lastAsked()?.q).toBe(['status:owned -is:place', term].filter(Boolean).join(' '))
    expect(router.currentRoute.value.query).not.toHaveProperty('sort')
    expect(router.currentRoute.value.query).not.toHaveProperty('direction')
    expect(menu(view).props('modelValue')).toBe(term ? term.split(':')[1] : 'name')
  })

  it('an older link with search and filters keeps them, the sort a term after them', async () => {
    // An older link's status comes in as the query's status:owned.
    const { router, view } = await open('/things?sort=price&direction=asc&q=lamp&status=owned')
    expect(lastAsked()).toMatchObject({ q: 'lamp status:owned sort:price' })
    expect(lastAsked()?.status).toBeUndefined()

    await pickDirection(view, 'desc')
    await settled()
    expect(lastAsked()).toMatchObject({ q: 'lamp status:owned sort:price:desc' })
    expect(router.currentRoute.value.query).toMatchObject({
      q: 'lamp status:owned sort:price:desc',
    })
    expect(router.currentRoute.value.query).not.toHaveProperty('status')
  })

  it('shows what a price sort goes by, and only then', async () => {
    const { view } = await open()
    expect(view.text()).not.toContain('₴1,260')
    expect(view.text()).toContain('3 inside')

    await type('sort:price')
    expect(view.find('.t-tree__row--match [title="₴1,260"]').exists()).toBe(true)
    // No price to show: what is inside keeps its place.
    expect(view.text()).toContain('3 inside')
  })

  it('cards show the total as well', async () => {
    const { view } = await open('/things?view=cards&sort=price')
    expect(view.find('.t-tile [title="₴1,260"]').exists()).toBe(true)

    await pickField(view, 'name')
    await settled()
    expect(view.text()).not.toContain('₴1,260')
  })
})

describe('sorting by warranty', () => {
  const offered = (view: NonNullable<typeof wrapper>) =>
    (view.findComponent(SelectChip).props('options') as { value: string }[]).map(
      (option) => option.value,
    )

  it('starts with the warranty ending soonest and shows each end date', async () => {
    const { view } = await open()
    expect(offered(view)).toContain('warranty')
    expect(view.text()).not.toContain('1 Mar 2027')

    await pickField(view, 'warranty')
    await settled()
    expect(box()?.value).toBe('sort:warranty')
    expect(view.find('.t-tree__row--match [title="1 Mar 2027"]').exists()).toBe(true)
    // No warranty to show: what is inside keeps its place.
    expect(view.text()).toContain('3 inside')
  })

  it('cards show the end date as well', async () => {
    const { view } = await open('/things?view=cards&sort=warranty')
    expect(view.find('.t-tile [title="1 Mar 2027"]').exists()).toBe(true)
  })

  it('is not offered while the workspace hides the warranty field', async () => {
    api.builtinClasses.mockResolvedValue(builtins(['warranty_until', 'vendor']))
    const { view } = await open()
    expect(offered(view)).toEqual(['name', 'added', 'bought', 'price'])
  })

  it('a sort: by a hidden warranty still orders the list: the search decides, the menu shows it', async () => {
    api.builtinClasses.mockResolvedValue(builtins(['warranty_until']))
    const { view } = await open('/things?sort=warranty&direction=desc&q=lamp')
    expect(box()?.value).toBe('lamp sort:warranty:desc')
    expect(lastAsked()).toMatchObject({ q: 'lamp sort:warranty:desc' })
    expect(offered(view)).toEqual(['name', 'added', 'bought', 'price', 'warranty'])
    expect(menu(view).props('modelValue')).toBe('warranty')
    // Not one the menu offers while hidden: Custom, its term in the tip.
    const options = menu(view).props('options') as { value: string; label: string }[]
    expect(options.at(-1)?.label).toBe('Custom')
    expect(tipTerm(view)).toBe('sort:warranty:desc')
  })

  it('an older address keeps a place over the default when its sort is the default order', async () => {
    const place = '2c8d5e9a-4c6d-4e3f-9a0b-3456789abcde'
    const { router } = await open(`/things?default=1&place=${place}&sort=name&direction=asc`)
    expect(router.currentRoute.value.query).toEqual({ default: '1', place })
  })

  it('stays offered when the built-in classes cannot be read, and the filters still fill', async () => {
    api.builtinClasses.mockRejectedValue(new Error('offline'))
    api.tags.mockResolvedValue([{ name: 'Light' }])
    const { view } = await open('/things?sort=warranty')
    expect(offered(view)).toContain('warranty')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place sort:warranty' })
    view.findComponent(FilterToolbar).vm.$emit('update:showFilters', true)
    await flushPromises()
    const tagOptions = view
      .findAllComponents(ComboBox)
      .flatMap((select) => select.props('options') as { value: string }[])
    expect(tagOptions.map((option) => option.value)).toContain('Light')
  })
})

describe('sorting by the day bought', () => {
  const offered = (view: NonNullable<typeof wrapper>) =>
    (view.findComponent(SelectChip).props('options') as { value: string }[]).map(
      (option) => option.value,
    )

  it('starts with the last bought and shows each day', async () => {
    api.listThings.mockResolvedValue({
      items: [thing('drill', null, 1, 'EUR', null, '2026-04-02'), thing('box', null)],
      next_cursor: null,
      has_more: false,
      total: 2,
    })
    const { view } = await open()
    await pickField(view, 'bought')
    await settled()
    expect(box()?.value).toBe('sort:bought:desc')
    expect(view.find('.t-tree__row--match [title="2 Apr 2026"]').exists()).toBe(true)
  })

  it('is not offered while the workspace hides the day bought', async () => {
    api.builtinClasses.mockResolvedValue(builtins(['purchased_at']))
    const { view } = await open()
    expect(offered(view)).not.toContain('bought')
  })

  it('the menu offers the general sorts alone, whatever fields the classes have', async () => {
    api.classes.mockResolvedValueOnce({
      items: [
        {
          id: 'c1',
          name: 'Server',
          fields: [
            { id: 'f1', name: 'RAM', type: 'number', unit: 'GB' },
            { id: 'f2', name: 'Hostname', type: 'text' },
          ],
        },
      ],
    })
    const { view } = await open()
    const options = view.findComponent(SelectChip).props('options') as { value: string }[]
    expect(options.map((one) => one.value)).toEqual([
      'name',
      'added',
      'bought',
      'price',
      'warranty',
    ])
  })
})

describe('sort: in the search', () => {
  it('a typed sort: term sets the menu and the arrow as it is typed', async () => {
    const { view } = await open()
    await type('lamp sort:price:desc')
    expect(menu(view).props('modelValue')).toBe('price')
    expect(arrow(view).props('modelValue')).toBe('desc')

    await type('lamp sort:added')
    expect(menu(view).props('modelValue')).toBe('added')
    expect(arrow(view).props('modelValue')).toBe('asc')

    await type('lamp')
    expect(menu(view).props('modelValue')).toBe('name')
  })

  it("a class field's sort shows as Custom, chosen, in the menu, its term in a tip; the arrow still turns it", async () => {
    api.classes.mockResolvedValueOnce({
      items: [
        {
          id: 'c1',
          name: 'Server',
          fields: [{ id: 'f1', name: 'RAM', type: 'number', unit: 'GB' }],
        },
      ],
    })
    const { view } = await open()
    await type('sort:server.ram:desc')
    expect(menu(view).props('modelValue')).toBe('server.ram')
    const options = menu(view).props('options') as { value: string; label: string }[]
    expect(options.map((one) => one.value)).toEqual([
      'name',
      'added',
      'bought',
      'price',
      'warranty',
      'server.ram',
    ])
    expect(options.at(-1)?.label).toBe('Custom')
    // Reached without a hover too: a tip a tap or a key opens, named with the term.
    expect(tipTerm(view)).toBe('sort:server.ram:desc')
    expect(arrow(view).props('modelValue')).toBe('desc')

    await pickDirection(view, 'asc')
    await settled()
    expect(box()?.value).toBe('sort:server.ram')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place sort:server.ram' })
    expect(tipTerm(view)).toBe('sort:server.ram')

    // A general sort replaces it, the tip gone with Custom.
    await pickField(view, 'price')
    await settled()
    expect(box()?.value).toBe('sort:price:desc')
    expect(menu(view).props('options')).toHaveLength(5)
    expect(tipTerm(view)).toBeUndefined()
  })

  it('with several sort: terms the controls show the first and change only it', async () => {
    const { view } = await open()
    await type('sort:price lamp sort:name:desc')
    expect(menu(view).props('modelValue')).toBe('price')
    expect(arrow(view).props('modelValue')).toBe('asc')

    await pickField(view, 'added')
    await settled()
    expect(box()?.value).toBe('sort:added:desc sort:name:desc lamp')
    await pickDirection(view, 'asc')
    await settled()
    expect(box()?.value).toBe('sort:added sort:name:desc lamp')
    expect(lastAsked()).toMatchObject({
      q: 'status:owned -is:place sort:added sort:name:desc lamp',
    })
  })

  it("a default search's sort shows in the controls; a pick writes its own term over it, never sort:any", async () => {
    api.settings.mockResolvedValueOnce({
      default_currency: 'EUR',
      warranty_soon_days: 30,
      warranty_ended_days: 7,
      default_search: 'status:owned sort:price',
    })
    const { view } = await open()
    expect(box()?.value).toBe('')
    expect(menu(view).props('modelValue')).toBe('price')
    // Its own direction, A to Z here, not the dearest first a pick of Price starts at.
    expect(arrow(view).props('modelValue')).toBe('asc')

    await pickField(view, 'name')
    await settled()
    expect(box()?.value).toBe('sort:name')
    expect(lastAsked()).toMatchObject({ q: 'status:owned sort:name' })

    // The default's own order again: the box says nothing, the default sorts.
    await pickField(view, 'price')
    await settled()
    expect(box()?.value).toBe('')
    expect(lastAsked()).toMatchObject({ q: 'status:owned sort:price' })

    await pickDirection(view, 'desc')
    await settled()
    expect(box()?.value).toBe('sort:price:desc')
    expect(lastAsked()).toMatchObject({ q: 'status:owned sort:price:desc' })
  })

  it('sort:any typed still reads: the default lets go and the list goes by names', async () => {
    api.settings.mockResolvedValueOnce({
      default_currency: 'EUR',
      warranty_soon_days: 30,
      warranty_ended_days: 7,
      default_search: 'status:owned sort:price:desc',
    })
    const { view } = await open()
    await type('sort:any')
    expect(lastAsked()).toMatchObject({ q: 'status:owned sort:any', sort: 'name' })
    expect(menu(view).props('modelValue')).toBe('name')

    await pickField(view, 'added')
    await settled()
    expect(box()?.value).toBe('sort:added:desc')
  })

  it('an address from before sort: (?sort=server.ram) opens with the term in the box', async () => {
    const { router } = await open('/things?sort=server.ram&direction=desc')
    expect(box()?.value).toBe('sort:server.ram:desc')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place sort:server.ram:desc' })
    expect(lastAsked()).not.toHaveProperty('sort_field')
    expect(router.currentRoute.value.query.sort).toBeUndefined()
  })
})

describe('what the page opens on', () => {
  const hint = () =>
    (wrapper?.element as Element).querySelector<HTMLAnchorElement>('.t-default-search')

  it('opens on the default search, the box empty, the address clean, no chips', async () => {
    const { router, view } = await open()
    expect(api.listThings.mock.calls[0]?.[0]).toMatchObject({ q: 'status:owned -is:place' })
    expect(router.currentRoute.value.query).toEqual({})
    expect(box()?.value).toBe('')
    // The filters are said once, by the search; nothing under it repeats them.
    expect(view.find('[aria-label="Filters set"]').exists()).toBe(false)
    expect(view.text()).not.toContain('No places')
    // The count says the default applies, its query a hover away, its setting a click.
    expect(view.text()).toContain('2 things · default search')
    expect(hint()?.title).toBe('Default search: status:owned -is:place')
    expect(hint()?.getAttribute('href')).toBe('/settings/general#default-search')
  })

  it("a typed term about a key replaces the default's term on it; key:any drops it", async () => {
    const { router } = await open()
    await type('lamp')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place lamp' })
    expect(router.currentRoute.value.query).toMatchObject({ q: 'lamp', default: '1' })
    await type('status:wanted')
    expect(lastAsked()).toMatchObject({ q: '-is:place status:wanted' })
    await type('is:place')
    expect(lastAsked()).toMatchObject({ q: 'status:owned is:place' })
    await type('status:any is:any')
    expect(lastAsked()).toMatchObject({ q: 'status:any is:any' })
    await type('')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place' })
    expect(router.currentRoute.value.query).toEqual({})
  })

  it('a reload of what was typed over the default searches the same', async () => {
    await open('/things?q=status%3Awanted&default=1')
    expect(api.listThings.mock.calls[0]?.[0]).toMatchObject({ q: '-is:place status:wanted' })
    expect(box()?.value).toBe('status:wanted')
  })

  it('the default search the workspace set is the one asked for, from the first request', async () => {
    api.settings.mockResolvedValueOnce({
      default_currency: 'EUR',
      warranty_soon_days: 30,
      warranty_ended_days: 7,
      default_search: 'tag:lab',
    })
    const { view } = await open()
    // Once: reading the setting is no change of it to search again for.
    expect(listAsked().map((query) => query?.q)).toEqual(['tag:lab'])
    expect(hint()?.title).toBe('Default search: tag:lab')
    await type('tag:old')
    expect(lastAsked()).toMatchObject({ q: 'tag:old' })
    expect(view.text()).toContain('default search')
  })

  it('a default saved in Settings over the page applies at once', async () => {
    await open()
    const settings = useSettingsStore()
    settings.adoptDefaultSearch(String(workspaceStore.activeWorkspaceId ?? ''), 'status:gone')
    await settled()
    expect(lastAsked()).toMatchObject({ q: 'status:gone' })
    settings.adoptDefaultSearch(String(workspaceStore.activeWorkspaceId ?? ''), '')
    await settled()
    expect(lastAsked()?.q).toBeUndefined()
    // Everything: nothing for the count to say.
    expect(hint()).toBeNull()
  })

  it('Back to the address that says nothing brings the default search back', async () => {
    const { router } = await open()
    await router.push('/things?q=lamp')
    await settled()
    expect(lastAsked()).toMatchObject({ q: 'lamp' })
    expect(hint()).toBeNull()
    router.back()
    await new Promise((resolve) => setTimeout(resolve, 50))
    await settled()
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place' })
    expect(box()?.value).toBe('')
  })

  it('a place picked by its id keeps the defaults in the address, so reopening it finds the same', async () => {
    const garage = '0f6a3c7e-2a4b-4c1d-9e8f-123456789abc'
    const shed = '1b7c4d8f-3b5c-4d2e-8f9a-23456789abcd'
    const box = '2c8d5e9a-4c6d-4e3f-9a0b-3456789abcde'
    api.placeTree.mockResolvedValue({
      items: [
        { id: garage, name: 'Garage', parent_id: null },
        { id: shed, name: 'Shed', parent_id: null },
        { id: box, name: 'Box', parent_id: garage },
        { id: '3d9e6f0b-5d7e-4f4a-8b1c-456789abcdef', name: 'Box', parent_id: shed },
      ],
    })
    const { router, view } = await open()
    view.findComponent(FilterToolbar).vm.$emit('update:showFilters', true)
    await flushPromises()
    const place = view
      .findAllComponents(ComboBox)
      .find((node) => node.find('input').attributes('aria-label') === 'Place')
    place?.vm.$emit('update:modelValue', box)
    await settled()
    // Two places of that name: searched within the one picked, by its id.
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place', within: box })
    const written = router.currentRoute.value.fullPath
    expect(router.currentRoute.value.query).toMatchObject({ place: box })

    api.listThings.mockClear()
    wrapper?.unmount()
    await open(written)
    expect(api.listThings.mock.calls[0]?.[0]).toMatchObject({
      q: 'status:owned -is:place',
      within: box,
    })
  })

  it('an address that says what to find is left as it is', async () => {
    await open('/things?q=')
    expect(lastAsked()?.q).toBeUndefined()
    api.listThings.mockClear()
    wrapper?.unmount()
    await open('/things?tag=lab')
    expect(api.listThings.mock.calls[0]?.[0]).toMatchObject({ q: 'tag:lab' })
  })

  it('the Places filter writes -is:place, is:place or neither', async () => {
    const { view } = await open('/things?q=')
    view.findComponent(FilterToolbar).vm.$emit('update:showFilters', true)
    await flushPromises()
    const places = (view.element as Element).querySelector<HTMLSelectElement>(
      'select[aria-label="Places"]',
    )
    if (!places) throw new Error('no Places filter')
    const only = [...places.options].find((option) => option.text === 'Only places')
    places.value = only?.value ?? ''
    places.dispatchEvent(new Event('change'))
    await settled()
    expect(lastAsked()).toMatchObject({ q: 'is:place' })
  })

  it('over the default, the filters show its terms and clearing one undoes it', async () => {
    const { router, view } = await open()
    view.findComponent(FilterToolbar).vm.$emit('update:showFilters', true)
    await flushPromises()
    const select = (label: string) =>
      (view.element as Element).querySelector<HTMLSelectElement>(`select[aria-label="${label}"]`)
    const shown = (label: string) => {
      const found = select(label)
      return found?.options[found.selectedIndex]?.text
    }
    expect([shown('Status'), shown('Places')]).toEqual(['Owned', 'Without places'])
    const pick = async (label: string, text: string) => {
      const found = select(label) as HTMLSelectElement
      found.value = [...found.options].find((option) => option.text === text)?.value ?? ''
      found.dispatchEvent(new Event('change'))
      await settled()
    }
    await pick('Places', 'With places')
    expect(lastAsked()).toMatchObject({ q: 'status:owned is:any' })
    await pick('Status', 'Any status')
    expect(lastAsked()).toMatchObject({ q: 'is:any status:any' })
    expect([shown('Status'), shown('Places')]).toEqual(['Any status', 'With places'])
    expect(router.currentRoute.value.query).toMatchObject({ default: '1' })
    await pick('Status', 'Wanted')
    expect(lastAsked()).toMatchObject({ q: 'is:any status:wanted' })
  })
})

describe('the detailed filters', () => {
  /** Picks the row of a native select by what it says, as a user would. */
  async function choose(select: HTMLSelectElement | null, label: string) {
    const row = select && [...select.options].find((option) => option.text === label)
    if (!select || !row) throw new Error(`no option ${label}`)
    select.value = row.value
    select.dispatchEvent(new Event('change'))
    await flushPromises()
  }

  it('asks for the status picked, and for any status again', async () => {
    const { router, view } = await open('/things?q=')
    view.findComponent(FilterToolbar).vm.$emit('update:showFilters', true)
    await flushPromises()
    // The filters are in the kit's panel, a popover of the page's own tree (not on the body).
    const status = () =>
      (view.element as Element).querySelector<HTMLSelectElement>('select[aria-label="Status"]')
    await choose(status(), 'Owned')
    await settled()
    expect(lastAsked()).toMatchObject({ q: 'status:owned' })
    expect(router.currentRoute.value.query).toMatchObject({ q: 'status:owned' })

    await choose(status(), 'Any status')
    await settled()
    expect(lastAsked()?.q).toBeUndefined()
    expect(router.currentRoute.value.query.q).toBe('')
  })

  it('narrows the tags to what is typed, and lets any tag through again', async () => {
    api.tags.mockResolvedValue([{ name: 'Light' }, { name: 'Lamp' }, { name: 'Tool' }])
    const { router, view } = await open('/things?q=')
    view.findComponent(FilterToolbar).vm.$emit('update:showFilters', true)
    await flushPromises()
    const tag = view
      .findAllComponents(ComboBox)
      .find((node) => node.find('input').attributes('aria-label') === 'Tag')
    if (!tag) throw new Error('no Tag picker')
    const rows = () => tag.findAll('.ik-combo__option').map((row) => row.text())
    expect(rows()).toEqual(['Any tag', 'Light', 'Lamp', 'Tool'])
    await tag.find('input').setValue('la')
    expect(rows()).toEqual(['Lamp'])
    await tag.find('.ik-combo__option').trigger('click')
    await settled()
    expect(lastAsked()).toMatchObject({ q: 'tag:Lamp' })
    expect(router.currentRoute.value.query).toMatchObject({ q: 'tag:Lamp' })

    await tag.find('input').setValue('')
    await tag.find('.ik-combo__option').trigger('click')
    await settled()
    expect(lastAsked()?.q).toBeUndefined()
    expect(router.currentRoute.value.query.q).toBe('')
  })

  it('asks for the place picked by its whole name, and everywhere again', async () => {
    const shed = '0f6a3c7e-2a4b-4c1d-9e8f-123456789abc'
    api.placeTree.mockResolvedValue({
      items: [
        { id: shed, name: 'Shed', parent_id: null },
        { id: '1b7c4d8f-3b5c-4d2e-8f9a-23456789abcd', name: 'Shelf', parent_id: shed },
      ],
    })
    const { router, view } = await open('/things?q=')
    view.findComponent(FilterToolbar).vm.$emit('update:showFilters', true)
    await flushPromises()
    const place = view
      .findAllComponents(ComboBox)
      .find((node) => node.find('input').attributes('aria-label') === 'Place')
    if (!place) throw new Error('no Place picker')
    const rows = () => place.findAll('.ik-combo__option').map((row) => row.text())
    expect(rows()).toEqual(['Everywhere', 'Shed', 'Shed › Shelf'])
    await place.find('input').setValue('shed')
    await place.find('.ik-combo__option').trigger('click')
    await settled()
    expect(lastAsked()).toMatchObject({ q: 'place=Shed' })
    expect(lastAsked()?.within).toBeUndefined()
    expect(router.currentRoute.value.query).toMatchObject({ q: 'place=Shed' })

    await place.find('input').setValue('')
    await place.find('.ik-combo__option').trigger('click')
    await settled()
    expect(lastAsked()?.q).toBeUndefined()
    expect(router.currentRoute.value.query.q).toBe('')
  })
})

describe('a Thing’s total', () => {
  it('is its price times its quantity, in its currency', () => {
    expect(thingTotal({ price: '420.00', quantity: 3, currency: 'UAH' })).toBe('₴1,260')
    expect(thingTotal({ price: '0.07', quantity: 3, currency: 'EUR' })).toBe('€0.21')
    expect(thingTotal({ price: '4.35', quantity: 100, currency: 'USD' })).toBe('$435')
    expect(thingTotal({ price: '0.00', quantity: 2, currency: 'EUR' })).toBe('€0')
    expect(thingTotal({ price: null, quantity: 2, currency: null })).toBe('')
  })
})
