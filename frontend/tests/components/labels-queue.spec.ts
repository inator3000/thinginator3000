// The Labels page remembers "To print" on the device, for each workspace:
// /labels opened bare shows it again (less what was deleted since), and a
// different set arriving (Print labels on the Things page, a link) asks
// whether to add it, replace the list with it or keep the list. Each row
// opens its Thing.
import { ApiError } from '@inator3000/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import LabelsPicker from '../../src/components/LabelsPicker.vue'
import NiimbotPrintPanel from '../../src/components/NiimbotPrintPanel.vue'
import LabelsView from '../../src/views/things/LabelsView.vue'

const id = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
const thing = (n: number) => ({
  id: id(n),
  name: `Thing ${n}`,
  asset_label: `000-${String(n).padStart(3, '0')}`,
  path: [],
  cover: null,
})
const KEY = 'thinginator.labels.queue.7'
const remembered = () => JSON.parse(localStorage.getItem(KEY) ?? 'null')
const remember = (...ns: number[]) => localStorage.setItem(KEY, JSON.stringify(ns.map(id)))
const deleted = new Set<string>()
const broken = new Set<string>()

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>
beforeEach(() => {
  api.getThing.mockImplementation(async (one: string) => {
    if (broken.has(one))
      throw new ApiError(new Response(null, { status: 500 }), 'Server Error', {
        detail: 'Something broke',
      })
    if (deleted.has(one))
      throw new ApiError(new Response(null, { status: 404 }), 'Not Found', {
        detail: 'Thing not found',
      })
    return thing(Number(one.slice(-12)))
  })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
  deleted.clear()
  broken.clear()
  vi.clearAllMocks()
})

async function labels(query: Record<string, string>) {
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
  } as never)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/labels', query })
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}
const listed = () =>
  [...document.querySelectorAll('[aria-label="To print"] [role="listitem"] strong')].map(
    (one) => one.textContent,
  )
const addressIds = () => router.currentRoute.value.query.ids
const asking = () => document.querySelector('dialog[open][data-testid="labels-arriving"]')
const button = (text: string, within: ParentNode = document) =>
  [...within.querySelectorAll('button')].find((one) => one.textContent?.trim() === text)

it('remembers the list as it loads and after each Add, Remove and Clear', async () => {
  await labels({ ids: [1, 2].map(id).join(',') })
  expect(remembered()).toEqual([id(1), id(2)])

  wrapper!.findComponent(LabelsPicker).vm.$emit('add', thing(3))
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2), id(3)])

  document.querySelector<HTMLButtonElement>('button[aria-label="Remove Thing 2"]')!.click()
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(3)])

  button('Clear')!.click()
  await flushPromises()
  expect(remembered()).toEqual([])
  expect(asking()).toBeNull()
})

it('shows the remembered list on /labels opened bare, said as ids, less a Thing deleted since', async () => {
  remember(4, 5, 6)
  deleted.add(id(5))
  await labels({})
  expect(listed()).toEqual(['Thing 4', 'Thing 6'])
  expect(document.body.textContent).not.toContain('could not be loaded')
  expect(addressIds()).toBe([4, 6].map(id).join(','))
  expect(remembered()).toEqual([id(4), id(6)])
})

it('loads the Things an address names less one deleted since', async () => {
  deleted.add(id(2))
  await labels({ ids: [1, 2, 3].map(id).join(',') })
  expect(listed()).toEqual(['Thing 1', 'Thing 3'])
})

it('asks before a different set arriving changes the list remembered; Add puts the new ones after it, each once', async () => {
  remember(1, 2)
  await labels({ ids: [2, 3].map(id).join(',') })
  expect(asking()?.textContent).toContain('You already have 2 labels to print')
  expect(remembered()).toEqual([id(1), id(2)])

  button('Add', asking()!)!.click()
  await vi.waitFor(() => expect(asking()).toBeNull())
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3'])
  expect(addressIds()).toBe([1, 2, 3].map(id).join(','))
  expect(remembered()).toEqual([id(1), id(2), id(3)])
})

it('counts only the Things new to the list, and offers no Add when none is', async () => {
  remember(1, 2)
  await labels({ ids: [2, 3, 4].map(id).join(',') })
  expect(asking()?.textContent).toContain('Add the 2 new labels')

  wrapper!.unmount()
  await labels({ ids: id(1) })
  expect(asking()?.textContent).toContain('Every label arriving is in it already')
  expect(button('Add', asking()!)).toBeUndefined()
  button('Replace', asking()!)!.click()
  await flushPromises()
  expect(listed()).toEqual(['Thing 1'])
})

it('keeps the list, asking nothing, when every Thing arriving was deleted', async () => {
  remember(1, 2)
  deleted.add(id(9))
  await labels({ ids: id(9) })
  expect(asking()).toBeNull()
  expect(listed()).toEqual(['Thing 1', 'Thing 2'])
  expect(addressIds()).toBe([1, 2].map(id).join(','))
  expect(remembered()).toEqual([id(1), id(2)])
})

it('Add holds at most 500 labels, and says the two together were more', async () => {
  remember(...Array.from({ length: 499 }, (_, at) => at + 1))
  await labels({ ids: [1000, 1001, 1002].map(id).join(',') })
  button('Add', asking()!)!.click()
  await flushPromises()
  expect(remembered()).toHaveLength(500)
  expect(remembered().at(-1)).toBe(id(1000))
  expect(document.body.textContent).toContain('only the first 500 labels are here')
})

it('opens bare with at most 500 of a longer list remembered', async () => {
  remember(...Array.from({ length: 501 }, (_, at) => at + 1))
  await labels({})
  expect(listed().length).toBeGreaterThan(0)
  expect(remembered()).toHaveLength(500)
})

it('keeps the address short enough to reload: a long list is the one remembered here', async () => {
  const many = Array.from({ length: 300 }, (_, at) => at + 1)
  // nginx refuses a request line past 8 KB.
  const line = () => router.resolve(router.currentRoute.value).href.length
  await labels({ ids: many.map(id).join(',') })
  expect(remembered()).toHaveLength(300)
  expect(line()).toBeLessThan(8000)
  expect(api.getThing).toHaveBeenCalledTimes(300)
  wrapper!.findComponent(LabelsPicker).vm.$emit('add', thing(301))
  await flushPromises()
  expect(line()).toBeLessThan(8000)
  expect(remembered()).toHaveLength(301)
  expect(api.getThing).toHaveBeenCalledTimes(300)

  // The address as it is now, opened again.
  const { query } = router.currentRoute.value
  wrapper!.unmount()
  await labels(query as Record<string, string>)
  expect(listed()[0]).toBe('Thing 1')
  expect(remembered()).toHaveLength(301)
})

it('a place of more than 500 loads no more than it shows, and says the place holds more', async () => {
  let asked = 0
  api.listThings.mockImplementation(async ({ cursor }: { cursor: string | null }) => {
    asked += 1
    const from = Number(cursor ?? 1)
    return {
      items: Array.from({ length: 200 }, (_, at) => thing(from + at)),
      has_more: from + 200 < 900,
      next_cursor: String(from + 200),
      total: 1000,
    }
  })
  await labels({ within: id(9000) })
  expect(remembered()).toHaveLength(500)
  expect(asked).toBeLessThanOrEqual(3)
  expect(document.body.textContent).toContain('That place holds more')
  expect(document.body.textContent).not.toContain('Together they are more')
})

it('offers no Add when the list is full, the Things arriving not fitting', async () => {
  remember(...Array.from({ length: 500 }, (_, at) => at + 1))
  await labels({ ids: [1001, 1002].map(id).join(',') })
  expect(asking()?.textContent).toContain('The list is full (500 labels)')
  expect(button('Add', asking()!)).toBeUndefined()
})

it('follows the list another tab remembers, so its next change does not write over it', async () => {
  remember(1, 2)
  await labels({})
  expect(listed()).toEqual(['Thing 1', 'Thing 2'])
  // Another tab: Print label for Thing 3, then Add.
  remember(1, 2, 3)
  window.dispatchEvent(new StorageEvent('storage', { key: KEY }))
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3'])
  expect(addressIds()).toBe([1, 2, 3].map(id).join(','))

  document.querySelector<HTMLButtonElement>('button[aria-label="Remove Thing 1"]')!.click()
  await flushPromises()
  expect(remembered()).toEqual([id(2), id(3)])
})

const otherTab = (...ns: number[]) => {
  remember(...ns)
  window.dispatchEvent(new StorageEvent('storage', { key: KEY }))
}
/** The first getThing for `n` waits until the returned function is called. */
function held(n: number) {
  let release = () => {}
  const gate = new Promise<void>((done) => {
    release = done
  })
  const real = api.getThing.getMockImplementation()!
  let first = true
  api.getThing.mockImplementation(async (one: string) => {
    if (one === id(n) && first) {
      first = false
      await gate
    }
    return real(one)
  })
  return async () => {
    release()
    await flushPromises()
  }
}

it('reloads nothing for another key changed in another tab', async () => {
  remember(1, 2)
  await labels({})
  const calls = api.getThing.mock.calls.length
  localStorage.setItem('thinginator.labels.format', 'a4-3x8')
  window.dispatchEvent(new StorageEvent('storage', { key: 'thinginator.labels.format' }))
  localStorage.setItem('thinginator.labels.queue.8', JSON.stringify([id(3)]))
  window.dispatchEvent(new StorageEvent('storage', { key: 'thinginator.labels.queue.8' }))
  await flushPromises()
  expect(api.getThing).toHaveBeenCalledTimes(calls)
  expect(listed()).toEqual(['Thing 1', 'Thing 2'])
})

it("keeps another tab's change made while the page asks, whatever the answer", async () => {
  remember(1, 2)
  await labels({ ids: id(5) })
  expect(asking()).not.toBeNull()
  otherTab(1, 2, 3)
  await flushPromises()
  button('Keep', asking()!)!.click()
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2), id(3)])
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3'])

  wrapper!.unmount()
  remember(1, 2)
  await labels({ ids: id(5) })
  otherTab(1, 2, 3)
  await flushPromises()
  button('Add', asking()!)!.click()
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2), id(5), id(3)])
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 5', 'Thing 3'])
})

it("keeps another tab's change made while the page loads", async () => {
  remember(1, 2)
  const release = held(2)
  const opening = labels({ ids: [1, 2].map(id).join(',') })
  await vi.waitFor(() => expect(api.getThing).toHaveBeenCalledWith(id(2)))
  otherTab(1, 2, 3)
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2), id(3)])
  await release()
  await opening
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2), id(3)])
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3'])
})

it("keeps another tab's change made while the page opens bare", async () => {
  remember(1, 2)
  const release = held(2)
  const opening = labels({})
  await vi.waitFor(() => expect(api.getThing).toHaveBeenCalledWith(id(2)))
  otherTab(1, 2, 3)
  await release()
  await opening
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2), id(3)])
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3'])
})

it('still asks about a set arriving when another tab changes the list while it loads', async () => {
  remember(1, 2)
  const release = held(5)
  const opening = labels({ ids: id(5) })
  await vi.waitFor(() => expect(api.getThing).toHaveBeenCalledWith(id(5)))
  otherTab(1, 2, 3)
  await release()
  await opening
  await flushPromises()
  expect(asking()?.textContent).toContain('Add the 1 new label')
  expect(addressIds()).toBe(id(5))
  button('Keep', asking()!)!.click()
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2), id(3)])
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3'])
})

it("keeps a Thing another tab took off out of this tab's next change", async () => {
  remember(1, 2)
  await labels({})
  // Written there; its event not here yet.
  remember(1)
  wrapper!.findComponent(LabelsPicker).vm.$emit('add', thing(3))
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(3)])
  expect(listed()).toEqual(['Thing 1', 'Thing 3'])
})

it('leaves out a Thing another tab remembered that was deleted since', async () => {
  remember(1, 2)
  await labels({})
  deleted.add(id(9))
  otherTab(1, 2, 9)
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2)])
  expect(listed()).toEqual(['Thing 1', 'Thing 2'])
  expect(api.getThing.mock.calls.filter(([one]) => one === id(9))).toHaveLength(1)
})

it('says so when the two tabs together hold more than 500', async () => {
  remember(...Array.from({ length: 499 }, (_, at) => at + 1))
  await labels({ ids: id(700) })
  // There: one more added, its event not here yet.
  remember(...Array.from({ length: 499 }, (_, at) => at + 1), 600)
  button('Add', asking()!)!.click()
  await flushPromises()
  const kept = remembered() as string[]
  expect(kept).toHaveLength(500)
  expect(kept.at(-1)).toBe(id(700))
  expect(document.body.textContent).toContain('only the first 500 labels are here')
})

it('says so when Replace and the other tab together hold more than 500', async () => {
  remember(...Array.from({ length: 499 }, (_, at) => at + 1))
  await labels({ ids: Array.from({ length: 500 }, (_, at) => id(at + 1001)).join(',') })
  // There: one more added, its event not here yet.
  remember(...Array.from({ length: 499 }, (_, at) => at + 1), 600)
  button('Replace', asking()!)!.click()
  await flushPromises()
  const kept = remembered() as string[]
  expect(kept).toHaveLength(500)
  expect(kept).not.toContain(id(600))
  expect(document.body.textContent).toContain('only the first 500 labels are here')
})

it("keeps saying the list was cut when it follows another tab's change", async () => {
  remember(...Array.from({ length: 499 }, (_, at) => at + 1))
  await labels({ ids: [1000, 1001].map(id).join(',') })
  button('Add', asking()!)!.click()
  await flushPromises()
  expect(document.body.textContent).toContain('only the first 500 labels are here')
  // There: Thing 1 taken off.
  otherTab(...Array.from({ length: 498 }, (_, at) => at + 2), 1000)
  await flushPromises()
  expect(listed()[0]).toBe('Thing 2')
  expect(document.body.textContent).toContain('only the first 500 labels are here')
})

it('lists a Thing both tabs added once', async () => {
  remember(1, 2)
  await labels({})
  remember(1, 2, 3)
  wrapper!.findComponent(LabelsPicker).vm.$emit('add', thing(3))
  await flushPromises()
  expect(remembered()).toEqual([id(1), id(2), id(3)])
})

it('keeps the set that failed to load, with Try again, when another tab changes the list', async () => {
  remember(1, 2)
  broken.add(id(9))
  await labels({ ids: id(9) })
  expect(button('Try again')).toBeDefined()
  otherTab(1, 2, 3)
  await flushPromises()
  expect(addressIds()).toBe(id(9))
  expect(button('Try again')).toBeDefined()
})

it("leaves the list as it is when a print starts while another tab's change is being fetched", async () => {
  remember(1, 2)
  await labels({ out: 'niimbot' })
  const panel = await vi.waitFor(() => {
    const found = wrapper!.findComponent(NiimbotPrintPanel)
    expect(found.exists()).toBe(true)
    return found
  })
  const release = held(3)
  otherTab(1, 2, 3)
  await flushPromises()
  panel.vm.$emit('update:busy', true)
  await release()
  expect(listed()).toEqual(['Thing 1', 'Thing 2'])
  panel.vm.$emit('update:busy', false)
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3'])
})

it("keeps the question open when it comes while another tab's change is being fetched", async () => {
  remember(1, 2)
  await labels({})
  const release = held(3)
  otherTab(1, 2, 3)
  await flushPromises()
  await router.push({ path: '/labels', query: { ids: id(5) } })
  await flushPromises()
  expect(asking()).not.toBeNull()
  await release()
  expect(asking()).not.toBeNull()
  expect(addressIds()).toBe(id(5))
})

it('shows at most 500 of a longer list another tab remembered', async () => {
  remember(1, 2)
  await labels({})
  otherTab(...Array.from({ length: 501 }, (_, at) => at + 1))
  await flushPromises()
  expect(remembered()).toHaveLength(500)
})

it("keeps another tab's change when a Remove here comes before the page shows it", async () => {
  remember(1, 2)
  await labels({})
  const release = held(3)
  otherTab(1, 2, 3)
  await flushPromises()
  document.querySelector<HTMLButtonElement>('button[aria-label="Remove Thing 1"]')!.click()
  await flushPromises()
  expect(remembered()).toEqual([id(2), id(3)])
  await release()
  expect(remembered()).toEqual([id(2), id(3)])
  expect(listed()).toEqual(['Thing 2', 'Thing 3'])
})

it("shows another tab's change only once the Niimbot print here is over", async () => {
  remember(1, 2)
  await labels({ out: 'niimbot' })
  const panel = await vi.waitFor(() => {
    const found = wrapper!.findComponent(NiimbotPrintPanel)
    expect(found.exists()).toBe(true)
    return found
  })
  panel.vm.$emit('update:busy', true)
  await flushPromises()
  otherTab(1, 2, 3)
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Thing 2'])
  panel.vm.$emit('update:busy', false)
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3'])
})

it('stops following other tabs once the page is gone', async () => {
  remember(1, 2)
  await labels({})
  wrapper!.unmount()
  wrapper = undefined
  const calls = api.getThing.mock.calls.length
  await router.push('/things')
  otherTab(1, 2, 3)
  await flushPromises()
  expect(api.getThing).toHaveBeenCalledTimes(calls)
  expect(router.currentRoute.value.fullPath).toBe('/things')
})

it('Replace keeps only the set arriving', async () => {
  remember(1, 2)
  await labels({ ids: [2, 3].map(id).join(',') })
  button('Replace', asking()!)!.click()
  await flushPromises()
  expect(listed()).toEqual(['Thing 2', 'Thing 3'])
  expect(remembered()).toEqual([id(2), id(3)])
})

it('Keep, and Escape, leave the remembered list as it was', async () => {
  remember(1, 2)
  await labels({ ids: id(3) })
  button('Keep', asking()!)!.click()
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Thing 2'])
  expect(addressIds()).toBe([1, 2].map(id).join(','))
  expect(remembered()).toEqual([id(1), id(2)])

  wrapper!.unmount()
  await labels({ ids: id(3) })
  expect(asking()).not.toBeNull()
  asking()!.dispatchEvent(new Event('cancel', { cancelable: true }))
  await vi.waitFor(() => expect(asking()).toBeNull())
  expect(listed()).toEqual(['Thing 1', 'Thing 2'])
  expect(addressIds()).toBe([1, 2].map(id).join(','))
  expect(remembered()).toEqual([id(1), id(2)])
})

it('asks nothing for the same Things arriving, nor for the page writing its own ids', async () => {
  remember(1, 2)
  await labels({ ids: [2, 1].map(id).join(',') })
  expect(asking()).toBeNull()
  expect(listed()).toEqual(['Thing 2', 'Thing 1'])

  wrapper!.findComponent(LabelsPicker).vm.$emit('add', thing(3))
  await flushPromises()
  expect(addressIds()).toBe([2, 1, 3].map(id).join(','))
  expect(asking()).toBeNull()
  expect(api.getThing).toHaveBeenCalledTimes(2)
})

it('asks nothing when every Thing remembered was deleted since', async () => {
  remember(8)
  deleted.add(id(8))
  await labels({ ids: id(3) })
  expect(asking()).toBeNull()
  expect(listed()).toEqual(['Thing 3'])
})

it("opens each row's Thing, its link one a new tab can open", async () => {
  await labels({ ids: [1, 2].map(id).join(',') })
  const links = [...document.querySelectorAll<HTMLAnchorElement>('[aria-label="To print"] a')]
  expect(links.map((one) => one.getAttribute('href'))).toEqual([
    `/things/${id(1)}`,
    `/things/${id(2)}`,
  ])
  links[0]!.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe(`/things/${id(1)}`)
  expect(remembered()).toEqual([id(1), id(2)])
})

// Custom labels: their ids are in the list, their texts beside it.
const TEXTS = 'thinginator.labels.custom.7'
const customs = (texts: Record<string, string>, copies = 1) =>
  localStorage.setItem(
    TEXTS,
    JSON.stringify(
      Object.fromEntries(
        Object.entries(texts).map(([one, text]) => [one, { text, align: 'center', copies }]),
      ),
    ),
  )

it('keeps a custom label when Things arriving are added, and forgets its text when they replace it', async () => {
  localStorage.setItem(KEY, JSON.stringify([id(1), 'custom:a']))
  customs({ 'custom:a': 'Fuses' })
  await labels({ ids: id(2) })
  expect(asking()?.textContent).toContain('You already have 2 labels to print')
  button('Add', asking()!)!.click()
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Fuses', 'Thing 2'])

  wrapper!.unmount()
  await labels({ ids: id(3) })
  button('Replace', asking()!)!.click()
  await flushPromises()
  expect(listed()).toEqual(['Thing 3'])
  expect(localStorage.getItem(TEXTS)).toBeNull()
})

it('shows a custom label another tab added, then its text as edited there', async () => {
  remember(1)
  await labels({})
  customs({ 'custom:a': 'Fuses' })
  localStorage.setItem(KEY, JSON.stringify([id(1), 'custom:a']))
  window.dispatchEvent(new StorageEvent('storage', { key: KEY }))
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Fuses'])

  customs({ 'custom:a': 'Spare fuses' })
  window.dispatchEvent(new StorageEvent('storage', { key: TEXTS }))
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Spare fuses'])
})

it("keeps the text of a custom label another tab added while this tab's list changes", async () => {
  remember(1, 2)
  await labels({})
  // Written there; its event not here yet.
  customs({ 'custom:a': 'Fuses' })
  localStorage.setItem(KEY, JSON.stringify([id(1), id(2), 'custom:a']))
  document.querySelector<HTMLButtonElement>('button[aria-label="Remove Thing 2"]')!.click()
  await flushPromises()
  expect(listed()).toEqual(['Thing 1', 'Fuses'])
})

it('leaves out a custom label this device does not know, asking the server nothing about it', async () => {
  await labels({ ids: `custom:elsewhere,${id(1)}` })
  expect(listed()).toEqual(['Thing 1'])
  expect(api.getThing.mock.calls.map(([one]) => one)).toEqual([id(1)])
})

it('counts a custom label’s copies among the 500', async () => {
  localStorage.setItem(KEY, JSON.stringify(['custom:a', 'custom:b', 'custom:c', 'custom:d']))
  customs({ 'custom:a': 'A', 'custom:b': 'B', 'custom:c': 'C', 'custom:d': 'D' }, 99)
  const many = Array.from({ length: 200 }, (_, at) => id(at + 1)).join(',')
  await labels({ ids: many })
  expect(asking()?.textContent).toContain('You already have 396 labels to print')
  expect(asking()?.textContent).toContain('Add the 104 new labels')
  button('Add', asking()!)!.click()
  await flushPromises()
  expect(remembered()).toHaveLength(4 + 104)
  expect(document.body.textContent).toContain('only the first 500 labels are here')
})
