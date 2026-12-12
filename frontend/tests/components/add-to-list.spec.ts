// A Thing's page puts it in the workspace's static lists: the dialog offers
// each of them (never a saved search), Add with the note written, Remove
// once it is in, and a new list made there takes it at once. The header
// names the lists it is in, each a link to its page.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { defineComponent, h, ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingListRef } from '../../src/api/contracts'
import { SEARCH, settle, thing, typeInto, WISHLIST } from './lists-support'

const api = vi.hoisted(() => ({
  lists: vi.fn(),
  createList: vi.fn(),
  addListItem: vi.fn(),
  removeListItem: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import AddToListModal from '../../src/components/AddToListModal.vue'
import ThingHeader from '../../src/components/ThingHeader.vue'

const LENS = thing('Lens')
const GIFTS = { ...WISHLIST, id: 'l-gifts', name: 'Gifts', item_count: 1 }
let wrapper: ReturnType<typeof mount> | undefined
const held = ref<ThingListRef[]>([])

const Host = defineComponent({
  setup() {
    const show = ref(true)
    return () => [
      h(AddToListModal, {
        show: show.value,
        'onUpdate:show': (next: boolean) => {
          show.value = next
        },
        lists: held.value,
        'onUpdate:lists': (next: ThingListRef[]) => {
          held.value = next
        },
        thing: { id: LENS.id, name: LENS.name },
      }),
      h(ConfirmHost),
    ]
  },
})

async function open() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  wrapper = mount(Host, { global: { plugins: [router, createPinia()] }, attachTo: document.body })
  await settle()
}

/** A button of the open question titled `title` that reads `label`. */
function answer(title: string, label: string) {
  const question = [...document.querySelectorAll<HTMLElement>('dialog[open]')].find((one) =>
    one.textContent?.includes(title),
  )
  expect(question, title).toBeDefined()
  const found = [...(question?.querySelectorAll('button') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )
  expect(found, label).toBeDefined()
  found?.click()
}

const rowOf = (name: string) =>
  [...document.querySelectorAll<HTMLElement>('dialog[open] .ik-row')].find(
    (one) => one.querySelector('.t-strong')?.textContent?.trim() === name,
  )

beforeEach(() => {
  held.value = [{ id: GIFTS.id, name: 'Gifts' }]
  api.lists.mockResolvedValue({ items: [GIFTS, SEARCH, WISHLIST] })
  api.addListItem.mockResolvedValue({})
  api.removeListItem.mockResolvedValue({})
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

describe('Add to list', () => {
  it('offers the static lists only, and the ones it is in to take it out of', async () => {
    await open()
    const rows = [...document.querySelectorAll('dialog[open] .ik-row .t-strong')].map((one) =>
      one.textContent?.trim(),
    )
    expect(rows).toEqual(['Gifts', 'Wishlist'])
    expect(rowOf('Gifts')?.textContent).toContain('Remove')
    expect(rowOf('Wishlist')?.textContent).toContain('Add')
  })

  it('shows taking it out of a list as a quiet red button, putting it in as a soft one', async () => {
    await open()
    const remove = rowOf('Gifts')?.querySelector<HTMLElement>('[aria-label="Take it out of Gifts"]')
    const add = rowOf('Wishlist')?.querySelector<HTMLElement>('[aria-label="Add to Wishlist"]')
    expect(remove?.classList.contains('ik-button--quiet')).toBe(true)
    expect(remove?.classList.contains('ik-button--danger')).toBe(true)
    expect(add?.classList.contains('ik-button--soft')).toBe(true)
  })

  it('puts it in a list with the note written, and the page learns it', async () => {
    await open()
    await typeInto('Note in the list for this thing', ' the 50mm one ')
    rowOf('Wishlist')?.querySelector<HTMLButtonElement>('[aria-label="Add to Wishlist"]')?.click()
    await flushPromises()
    expect(api.addListItem).toHaveBeenCalledWith('l-wish', LENS.id, 'the 50mm one')
    expect(held.value.map((one) => one.name)).toEqual(['Gifts', 'Wishlist'])
    expect(rowOf('Wishlist')?.textContent).toContain('Remove')
  })

  it('asks before taking it out of a list: its note and reservations do not come back', async () => {
    await open()
    const takeOut = () =>
      rowOf('Gifts')?.querySelector<HTMLButtonElement>('[aria-label="Take it out of Gifts"]')

    takeOut()?.click()
    await settle()
    answer('Take “Lens” out of “Gifts”?', 'Cancel')
    await settle()
    expect(api.removeListItem).not.toHaveBeenCalled()
    expect(held.value.map((one) => one.name)).toEqual(['Gifts'])

    takeOut()?.click()
    await settle()
    answer('Take “Lens” out of “Gifts”?', 'Take out')
    await settle()
    expect(api.removeListItem).toHaveBeenCalledTimes(1)
    expect(api.removeListItem).toHaveBeenCalledWith('l-gifts', LENS.id)
    expect(held.value.map((one) => one.name)).toEqual([])
  })

  it('makes a new static list and puts it in at once', async () => {
    api.createList.mockResolvedValue({ ...WISHLIST, id: 'l-sell', name: 'To sell', item_count: 0 })
    await open()
    await typeInto('New list name', 'To sell')
    ;[...document.querySelectorAll<HTMLButtonElement>('dialog[open] button')]
      .find((one) => one.textContent?.trim() === 'Create and add')
      ?.click()
    await flushPromises()
    expect(api.createList).toHaveBeenCalledWith({ kind: 'static', name: 'To sell' })
    expect(api.addListItem).toHaveBeenCalledWith('l-sell', LENS.id, null)
    expect(held.value.map((one) => one.name)).toEqual(['Gifts', 'To sell'])
  })
})

describe('the Thing page header', () => {
  it('names the lists the Thing is in, each a link to its list', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
    })
    wrapper = mount(ThingHeader, {
      props: {
        thing: { ...LENS, details_shown: false } as never,
        lists: [
          { id: 'l-gifts', name: 'Gifts' },
          { id: 'l-wish', name: 'Wishlist' },
        ],
      },
      global: { plugins: [router, createPinia()] },
      attachTo: document.body,
    })
    await flushPromises()
    const links = [...document.querySelectorAll<HTMLAnchorElement>('a[aria-label^="In list "]')]
    expect(
      links.map((one) => [
        one.getAttribute('aria-label'),
        one.textContent?.trim(),
        one.getAttribute('href'),
      ]),
    ).toEqual([
      ['In list Gifts', 'Gifts', '/lists/l-gifts'],
      ['In list Wishlist', 'Wishlist', '/lists/l-wish'],
    ])
  })
})
