// The Add thing dialog on the Things page starts as the search shown pins a
// Thing down: a search of wanted things (typed, the workspace's default
// search, a dynamic list's) adds a wanted Thing, its button saying "Add
// wanted"; the search's one tag, class and place come along. What the
// search leaves open (owned or wanted, two places of one name) the dialog
// leaves as it always starts. Status is the dialog's first row.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const settings = vi.hoisted(() => ({ default_search: 'status:owned -is:place' }))
const api = vi.hoisted(() => ({
  lists: vi.fn(async () => ({ items: [] as unknown[] })),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false })),
  placeTree: vi.fn(async () => ({ items: [] as unknown[] })),
  places: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => [] as unknown[]),
  classes: vi.fn(async () => ({ items: [] as unknown[] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  imports: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: settings.default_search,
  })),
  nextAssetId: vi.fn(async () => ({ label: null })),
  createThing: vi.fn(async (body: Record<string, unknown>) => ({ id: 't-new', ...body })),
  applyClass: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ThingsView from '../../src/views/things/ThingsView.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  vi.clearAllMocks()
  settings.default_search = 'status:owned -is:place'
  api.lists.mockResolvedValue({ items: [] })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.classes.mockResolvedValue({ items: [] })
  document.body.innerHTML = ''
})

async function openThings(path: string) {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const dialog = () => document.body.querySelector<HTMLElement>('dialog[open]')
const dialogButton = (label: string) =>
  [...(dialog()?.querySelectorAll('button') ?? [])].find((one) => one.textContent?.trim() === label)

async function openAdd() {
  const add = [...document.body.querySelectorAll('button')].find(
    (one) =>
      one.textContent?.trim() === 'Add thing' || one.getAttribute('aria-label') === 'Add thing',
  )
  if (!add) throw new Error('no Add thing')
  add.click()
  await flushPromises()
  await vi.waitFor(() => expect(dialogButton('Cancel')).toBeTruthy())
}

const checkedStatus = () =>
  dialog()
    ?.querySelector('[role="radiogroup"][aria-label="Status"] [aria-checked="true"]')
    ?.textContent?.trim()

const labels = () =>
  [...(dialog()?.querySelectorAll('.ik-field__label, label') ?? [])].map((one) =>
    one.textContent?.trim(),
  )

async function addNamed(name: string, button: string) {
  const input = dialog()?.querySelector<HTMLInputElement>('[data-focus="name"] input')
  if (!input) throw new Error('no Name')
  input.value = name
  input.dispatchEvent(new Event('input'))
  await flushPromises()
  const press = dialogButton(button)
  if (!press) throw new Error(`no ${button}`)
  press.click()
  await flushPromises()
  await vi.waitFor(() => expect(api.createThing).toHaveBeenCalledOnce())
  return api.createThing.mock.calls[0]?.[0] as Record<string, unknown>
}

describe('Add thing from a search', () => {
  it('adds a wanted Thing from a search of wanted things, its button saying so', async () => {
    await openThings('/things?q=status%3Awanted')
    await openAdd()
    expect(checkedStatus()).toBe('Wanted')
    expect(dialogButton('Add thing')).toBeUndefined()
    const sent = await addNamed('Steam Deck', 'Add wanted')
    expect(sent).toMatchObject({ name: 'Steam Deck', status: 'wanted' })
  })

  it.each([
    ['nothing typed, over the default search', '/things'],
    ['owned or wanted', '/things?q=status%3Aowned%7Cwanted'],
    ['a status left out', '/things?q=-status%3Agone'],
    ['all things', '/things?q='],
  ])('starts owned under a search that does not pin one status (%s)', async (_, path) => {
    await openThings(path)
    await openAdd()
    expect(checkedStatus()).toBe('Owned')
    expect(dialogButton('Add wanted')).toBeUndefined()
    expect(await addNamed('Drill', 'Add thing')).toMatchObject({ status: 'owned' })
  })

  it('starts gone under status:gone, its button still Add thing', async () => {
    await openThings('/things?q=status%3Agone')
    await openAdd()
    expect(checkedStatus()).toBe('Gone')
    expect(await addNamed('Old phone', 'Add thing')).toMatchObject({ status: 'gone' })
  })

  it("reads the workspace's default search as the page does", async () => {
    settings.default_search = 'status:wanted'
    await openThings('/things?q=cable&default=1')
    await openAdd()
    expect(checkedStatus()).toBe('Wanted')
  })

  it.each([
    ['nothing typed', '/things'],
    ['words typed over it', '/things?q=deck&default=1'],
    ['a tag typed over it', '/things?q=tag%3Agames&default=1'],
  ])(
    'adds a wanted Thing on the plain Things page of a workspace whose default search is status:wanted -is:place (%s)',
    async (_, path) => {
      settings.default_search = 'status:wanted -is:place'
      await openThings(path)
      await openAdd()
      expect(checkedStatus()).toBe('Wanted')
      expect(await addNamed('Steam Deck', 'Add wanted')).toMatchObject({ status: 'wanted' })
    },
  )

  it('a status typed over a wanted default search is the one Add starts with', async () => {
    settings.default_search = 'status:wanted -is:place'
    await openThings('/things?q=status%3Aowned%7Cwanted&default=1')
    await openAdd()
    expect(checkedStatus()).toBe('Owned')
  })

  it("follows a dynamic list's search", async () => {
    api.lists.mockResolvedValue({
      items: [
        {
          id: 'l1',
          kind: 'dynamic',
          name: 'Wish list',
          q: 'status:wanted',
          status: null,
          tag: null,
          place_id: null,
          view: 'table',
          columns: [],
          sort: 'name',
          sort_field: null,
          direction: null,
          note: null,
          things_count: 0,
          position: 0,
          created_at: '2026-11-01T10:00:00Z',
          updated_at: '2026-11-01T10:00:00Z',
        },
      ],
    })
    await openThings('/things?list=l1')
    await openAdd()
    expect(checkedStatus()).toBe('Wanted')
    expect(dialogButton('Add wanted')).toBeTruthy()
  })

  it("switching the status in the dialog switches the button's words", async () => {
    await openThings('/things')
    await openAdd()
    const wanted = [...(dialog()?.querySelectorAll<HTMLElement>('[role="radio"]') ?? [])].find(
      (one) => one.textContent?.trim() === 'Wanted',
    )
    wanted?.click()
    await flushPromises()
    expect(dialogButton('Add wanted')).toBeTruthy()
    expect(dialogButton('Add thing')).toBeUndefined()
  })

  it('puts Status first, over Name, and Name still takes the focus as it opens', async () => {
    await openThings('/things')
    await openAdd()
    const shown = labels()
    expect(shown.indexOf('Status')).toBeGreaterThanOrEqual(0)
    // Name's caption carries its hint ("Auto"): the first caption that starts with it.
    const nameAt = shown.findIndex((label) => label?.startsWith('Name'))
    expect(nameAt).toBeGreaterThanOrEqual(0)
    expect(shown.indexOf('Status')).toBeLessThan(nameAt)
    const name = dialog()?.querySelector('[data-focus="name"] input')
    await vi.waitFor(() => expect(document.activeElement).toBe(name))
  })

  it("brings the search's one tag (as the workspace spells it), class and place", async () => {
    api.tags.mockResolvedValue([{ id: 'tg1', name: 'USB-C', things_count: 3 }])
    api.classes.mockResolvedValue({
      items: [
        {
          id: 'c-cable',
          name: 'Cable',
          description: null,
          things_count: 0,
          created_at: '2026-10-19T10:00:00Z',
          updated_at: '2026-10-19T10:00:00Z',
          fields: [],
        },
      ],
    })
    api.placeTree.mockResolvedValue({
      items: [
        { id: 'p-house', name: 'House', parent_id: null },
        { id: 'p-box', name: 'Cable box', parent_id: 'p-house' },
      ],
    })
    await openThings(
      '/things?q=status%3Awanted%20tag%3Ausb-c%20class%3Acable%20place%3D%22cable%20box%22',
    )
    await openAdd()
    expect(dialog()?.textContent).toContain('Cable box')
    const sent = await addNamed('Anker 1m', 'Add wanted')
    expect(sent).toMatchObject({
      status: 'wanted',
      tags: ['USB-C'],
      parent_id: 'p-box',
      class_ids: ['c-cable'],
    })
  })

  it('a place: that one place alone answers is where it goes', async () => {
    api.placeTree.mockResolvedValue({
      items: [
        { id: 'p-garage', name: 'Garage', parent_id: null },
        { id: 'p-attic', name: 'Attic', parent_id: null },
      ],
    })
    await openThings('/things?q=place%3Agar')
    await openAdd()
    expect(await addNamed('Ladder', 'Add thing')).toMatchObject({ parent_id: 'p-garage' })
  })

  // in: and parent: name any Thing, by a part of its name (:) or the whole (=):
  // Add looks it up as name: or name= does, and goes there when one answers.
  const named = (things: { id: string; name: string; is_place: boolean; path: unknown[] }[]) =>
    api.listThings.mockImplementation(async (query?: { q?: string }) =>
      query?.q?.startsWith('name')
        ? { items: things as never[], next_cursor: null, has_more: false }
        : { items: [], next_cursor: null, has_more: false },
    )

  it('an in: that one Thing alone answers, place or not, is where it goes', async () => {
    named([
      {
        id: 't-pc',
        name: 'Gaming PC',
        is_place: false,
        path: [{ id: 'p-desk', name: 'Desk', is_place: true }],
      },
    ])
    await openThings('/things?q=in%3A%22gaming%20pc%22')
    await openAdd()
    expect(api.listThings).toHaveBeenCalledWith(
      expect.objectContaining({ q: 'name:"gaming pc"', limit: 2 }),
    )
    expect(dialog()?.textContent).toContain('Gaming PC')
    expect(await addNamed('RAM stick', 'Add thing')).toMatchObject({ parent_id: 't-pc' })
  })

  it('a parent= that one Thing alone answers is where it goes', async () => {
    named([{ id: 'p-rack', name: 'Rack', is_place: true, path: [] }])
    await openThings('/things?q=parent%3Drack')
    await openAdd()
    expect(api.listThings).toHaveBeenCalledWith(expect.objectContaining({ q: 'name=rack' }))
    expect(await addNamed('Switch', 'Add thing')).toMatchObject({ parent_id: 'p-rack' })
  })

  it('an in: that two Things answer leaves the place open', async () => {
    named([
      { id: 't-1', name: 'Shelf', is_place: true, path: [] },
      { id: 't-2', name: 'Shelf 2', is_place: true, path: [] },
    ])
    await openThings('/things?q=in%3Ashelf')
    await openAdd()
    expect((await addNamed('Box', 'Add thing')).parent_id ?? null).toBeNull()
  })

  it('an in: beside a parent: says no one Thing: nothing is looked up, the place left open', async () => {
    named([{ id: 'p-garage', name: 'Garage', is_place: true, path: [] }])
    await openThings('/things?q=in%3Agarage%20parent%3Ashelf')
    await openAdd()
    expect(api.listThings).not.toHaveBeenCalledWith(
      expect.objectContaining({ q: expect.stringMatching(/^name/) }),
    )
    expect((await addNamed('Box', 'Add thing')).parent_id ?? null).toBeNull()
  })

  it('leaves out what the search leaves open: two places of the name, an unknown tag, two classes', async () => {
    api.placeTree.mockResolvedValue({
      items: [
        { id: 'p-1', name: 'Shelf', parent_id: null },
        { id: 'p-2', name: 'Shelf', parent_id: null },
      ],
    })
    api.classes.mockResolvedValue({
      items: ['c-1', 'c-2'].map((id) => ({
        id,
        name: id === 'c-1' ? 'Server' : 'NAS',
        description: null,
        things_count: 0,
        created_at: '2026-10-19T10:00:00Z',
        updated_at: '2026-10-19T10:00:00Z',
        fields: [],
      })),
    })
    await openThings('/things?q=place%3Dshelf%20tag%3Anew-tag%20class%3Aserver%7Cnas')
    await openAdd()
    const sent = await addNamed('Disk', 'Add thing')
    expect(sent.parent_id ?? null).toBeNull()
    expect(sent.tags).toEqual([])
    expect(sent.class_ids ?? []).toEqual([])
  })
})
