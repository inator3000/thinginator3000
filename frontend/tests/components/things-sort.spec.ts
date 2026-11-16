// How the Things list is sorted: the toolbar's two controls, what the list
// then asks the API for, the address, and what is remembered between visits.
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
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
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

const lastAsked = () => api.listThings.mock.lastCall?.[0]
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

describe('sorting the Things list', () => {
  it('starts by name, A to Z, with nothing added to the address', async () => {
    const { router } = await open()
    expect(lastAsked()).toMatchObject({ sort: 'name', direction: 'asc' })
    expect(router.currentRoute.value.query).toEqual({})
  })

  it('picking a field asks for it, starting at its natural direction, and says so in the address', async () => {
    const { router, view } = await open()

    await pickField(view, 'price')
    expect(lastAsked()).toMatchObject({ sort: 'price', direction: 'desc' })
    expect(router.currentRoute.value.query).toMatchObject({ sort: 'price', direction: 'desc' })
    expect(api.listThings).toHaveBeenCalledTimes(2)

    await pickDirection(view, 'asc')
    expect(lastAsked()).toMatchObject({ sort: 'price', direction: 'asc' })
    expect(router.currentRoute.value.query).toMatchObject({ sort: 'price', direction: 'asc' })

    await pickField(view, 'added')
    expect(lastAsked()).toMatchObject({ sort: 'added', direction: 'desc' })

    await pickField(view, 'name')
    expect(lastAsked()).toMatchObject({ sort: 'name', direction: 'asc' })
    expect(router.currentRoute.value.query.sort).toBeUndefined()
    expect(router.currentRoute.value.query.direction).toBeUndefined()
  })

  it('the direction flips on its own and shows in the address, for names too', async () => {
    const { router, view } = await open()

    await pickDirection(view, 'desc')
    expect(lastAsked()).toMatchObject({ sort: 'name', direction: 'desc' })
    expect(router.currentRoute.value.query).toMatchObject({ sort: 'name', direction: 'desc' })
  })

  it('remembers the choice for the next visit', async () => {
    const first = await open()
    await pickField(first.view, 'price')
    await pickDirection(first.view, 'asc')
    first.view.unmount()
    wrapper = undefined
    api.listThings.mockClear()

    const { router } = await open()
    expect(lastAsked()).toMatchObject({ sort: 'price', direction: 'asc' })
    // The address says so too: a link copied here opens in this order, and it costs no second load.
    expect(router.currentRoute.value.query).toMatchObject({ sort: 'price', direction: 'asc' })
    expect(api.listThings).toHaveBeenCalledTimes(1)
  })

  it('a menu link that drops the sort from the address gets it back', async () => {
    const { router, view } = await open()
    await pickField(view, 'price')
    api.listThings.mockClear()

    await router.push('/things')
    await flushPromises()
    expect(router.currentRoute.value.query).toMatchObject({ sort: 'price', direction: 'desc' })
    expect(api.listThings).not.toHaveBeenCalled()

    // And it left no entry the same as this one: one Back leaves the list.
    router.back()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/dashboard')
  })

  it('Back still leaves the list when an older entry names another sort', async () => {
    const { router, view } = await open('/things?view=cards')
    await router.push('/things')
    await flushPromises()
    await pickField(view, 'price')

    router.back()
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({
      view: 'cards',
      sort: 'price',
      direction: 'desc',
    })

    router.back()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/dashboard')
  })

  it('a remembered sort joins the address without an entry of its own, and keeps its filters', async () => {
    localStorage.setItem('thinginator.sort.field', 'price')
    localStorage.setItem('thinginator.sort.direction', 'asc')
    const { router } = await open('/things?q=lamp')
    expect(router.currentRoute.value.query).toEqual({ q: 'lamp', sort: 'price', direction: 'asc' })

    router.back()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/dashboard')
  })

  it.each([
    ['/things?sort=weight&direction=asc', { sort: 'price', direction: 'asc' }],
    ['/things?sort=price&direction=sideways', { sort: 'price', direction: 'desc' }],
    ['/things?sort=added&direction=sideways', { sort: 'added', direction: 'desc' }],
  ])('a half-stale address %s is put right', async (url, address) => {
    localStorage.setItem('thinginator.sort.field', 'price')
    localStorage.setItem('thinginator.sort.direction', 'asc')
    const { router } = await open(url)
    expect(router.currentRoute.value.query).toEqual(address)
  })

  it('a wholly stale address is emptied', async () => {
    const { router } = await open('/things?sort=weight&direction=sideways')
    expect(router.currentRoute.value.query).toEqual({})
  })

  it('leaving for a Thing keeps its own address', async () => {
    const { router, view } = await open()
    await pickField(view, 'price')

    await router.push('/things/019f')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/things/019f')
  })

  it('a shared link opens as it was sent, and is remembered like any choice', async () => {
    localStorage.setItem('thinginator.sort.field', 'price')
    const first = await open('/things?sort=added&direction=asc')
    expect(lastAsked()).toMatchObject({ sort: 'added', direction: 'asc' })
    first.view.unmount()
    wrapper = undefined

    await open()
    expect(lastAsked()).toMatchObject({ sort: 'added', direction: 'asc' })
  })

  it('a link naming only the field starts at its natural direction', async () => {
    await open('/things?sort=price')
    expect(lastAsked()).toMatchObject({ sort: 'price', direction: 'desc' })
  })

  it('a stale or hand-edited address is dropped, not sent', async () => {
    await open('/things?sort=weight&direction=sideways')
    expect(lastAsked()).toMatchObject({ sort: 'name', direction: 'asc' })
  })

  it('search and filters go along with the sort, and the sort survives them', async () => {
    // An older link's status comes in as the query's status:owned.
    const { router, view } = await open('/things?sort=price&direction=asc&q=lamp&status=owned')
    expect(lastAsked()).toMatchObject({
      sort: 'price',
      direction: 'asc',
      q: 'lamp status:owned',
    })
    expect(lastAsked()?.status).toBeUndefined()

    await pickDirection(view, 'desc')
    expect(lastAsked()).toMatchObject({ direction: 'desc', q: 'lamp status:owned' })
    expect(router.currentRoute.value.query).toMatchObject({ q: 'lamp status:owned' })
    expect(router.currentRoute.value.query).not.toHaveProperty('status')
  })

  it('shows what a price sort goes by, and only then', async () => {
    const { view } = await open()
    expect(view.text()).not.toContain('₴1,260')
    expect(view.text()).toContain('3 inside')

    await pickField(view, 'price')
    expect(view.find('.t-thing-row [title="₴1,260"]').exists()).toBe(true)
    // No price to show: what is inside keeps its place.
    expect(view.text()).toContain('3 inside')
  })

  it('cards show the total as well', async () => {
    const { view } = await open('/things?view=cards&sort=price')
    expect(view.find('.t-tile [title="₴1,260"]').exists()).toBe(true)

    await pickField(view, 'name')
    expect(view.text()).not.toContain('₴1,260')
  })
})

describe('sorting by warranty', () => {
  const offered = (view: NonNullable<typeof wrapper>) =>
    (view.findComponent(SelectChip).props('options') as { value: string }[]).map(
      (option) => option.value,
    )

  it('starts with the warranty ending soonest and shows each end date', async () => {
    const { router, view } = await open()
    expect(offered(view)).toContain('warranty')
    expect(view.text()).not.toContain('1 Mar 2027')

    await pickField(view, 'warranty')
    expect(lastAsked()).toMatchObject({ sort: 'warranty', direction: 'asc' })
    expect(router.currentRoute.value.query).toMatchObject({ sort: 'warranty', direction: 'asc' })
    expect(view.find('.t-thing-row [title="1 Mar 2027"]').exists()).toBe(true)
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

  it('a list sorted by a hidden warranty goes back to names', async () => {
    api.builtinClasses.mockResolvedValue(builtins(['warranty_until']))
    const { router } = await open('/things?sort=warranty&direction=desc&q=lamp')
    expect(lastAsked()).toMatchObject({ sort: 'name', direction: 'asc', q: 'lamp' })
    expect(router.currentRoute.value.query).toEqual({ q: 'lamp' })
    expect(localStorage.getItem('thinginator.sort.field')).not.toContain('warranty')
  })

  it('stays offered when the built-in classes cannot be read, and the filters still fill', async () => {
    api.builtinClasses.mockRejectedValue(new Error('offline'))
    api.tags.mockResolvedValue([{ name: 'Light' }])
    const { view } = await open('/things?sort=warranty')
    expect(offered(view)).toContain('warranty')
    expect(lastAsked()).toMatchObject({ sort: 'warranty', direction: 'asc' })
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
    const { router, view } = await open()
    await pickField(view, 'bought')
    expect(lastAsked()).toMatchObject({ sort: 'bought', direction: 'desc' })
    expect(router.currentRoute.value.query).toMatchObject({ sort: 'bought', direction: 'desc' })
    expect(view.find('.t-thing-row [title="2 Apr 2026"]').exists()).toBe(true)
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
  const box = () =>
    (wrapper?.element as Element).querySelector<HTMLInputElement>(
      'input[aria-label="Search things"]',
    )
  async function type(text: string) {
    const input = box() as HTMLInputElement
    input.value = text
    input.dispatchEvent(new Event('input'))
    await settled()
  }
  const chip = (view: NonNullable<typeof wrapper>) => view.findComponent(SelectChip)

  it('the menu says the search sorts, without the arrow, and names its terms', async () => {
    const { view } = await open()
    await type('sort:server.ram:desc sort:name')
    expect(lastAsked()).toMatchObject({
      q: 'status:owned -is:place sort:server.ram:desc sort:name',
    })
    expect(chip(view).props('modelValue')).toBe('search')
    const options = chip(view).props('options') as { value: string; disabled?: boolean }[]
    expect(options.find((one) => one.value === 'search')).toMatchObject({ disabled: true })
    expect(view.findComponent(SortDirectionButton).exists()).toBe(false)
    expect(view.find('.t-sort').attributes('title')).toBe(
      'Sorted by sort:server.ram:desc sort:name in the search',
    )
  })

  it('picking a sort in the menu takes the terms out of the box and sorts by it', async () => {
    const { view } = await open()
    await type('lamp sort:price')
    await pickField(view, 'added')
    await settled()
    expect(box()?.value).toBe('lamp')
    expect(lastAsked()).toMatchObject({ q: 'status:owned -is:place lamp', sort: 'added' })
    expect(chip(view).props('modelValue')).toBe('added')
    expect(view.findComponent(SortDirectionButton).exists()).toBe(true)
  })

  it("a default search's sort holds until the box says its own; a menu pick lets go of it", async () => {
    api.settings.mockResolvedValueOnce({
      default_currency: 'EUR',
      warranty_soon_days: 30,
      warranty_ended_days: 7,
      default_search: 'status:owned sort:price:desc',
    })
    const { view } = await open()
    expect(chip(view).props('modelValue')).toBe('search')
    await type('sort:bought')
    expect(lastAsked()).toMatchObject({ q: 'status:owned sort:bought' })
    await pickField(view, 'name')
    await settled()
    // The default's own sort would order the list again: sort:any lets go of it.
    expect(box()?.value).toBe('sort:any')
    expect(lastAsked()).toMatchObject({ q: 'status:owned sort:any', sort: 'name' })
    expect(chip(view).props('modelValue')).toBe('name')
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
  const box = () =>
    (wrapper?.element as Element).querySelector<HTMLInputElement>(
      'input[aria-label="Search things"]',
    )
  async function type(text: string) {
    const input = box() as HTMLInputElement
    input.value = text
    input.dispatchEvent(new Event('input'))
    await settled()
  }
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
    expect(hint()?.getAttribute('href')).toBe('/settings/general')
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
    expect(api.listThings.mock.calls.map((call) => call[0]?.q)).toEqual(['tag:lab'])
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
