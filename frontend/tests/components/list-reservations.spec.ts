// Reservations on a list's public link. A visitor reserves a wanted Thing from
// its dialog; the browser makes the list's key (its recovery code) once and
// sends it again for everything after; what the dialog and the tiles say
// follows the server's answer. A code typed in, or a recovery link's
// fragment, brings a visitor's reservations to another browser. The list's
// owner turns reservations on, sees how many, and clears them.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { WISHLIST } from './lists-support'

const api = vi.hoisted(() => ({
  publicList: vi.fn(),
  reserve: vi.fn(),
  unreserve: vi.fn(),
  restoreReservations: vi.fn(),
  listShare: vi.fn(),
  listReservations: vi.fn(),
  updateList: vi.fn(),
  clearReservations: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { ApiError } from '@inator3000/ui-kit/api'
import { workspaceStore } from '../../src/api/client'
import ShareListModal from '../../src/components/ShareListModal.vue'
import {
  codeInFragment,
  formatCode,
  newVisitorKey,
  parseCode,
  recoveryLink,
} from '../../src/lib/reservations'
import PublicListView from '../../src/views/lists/PublicListView.vue'

const TOKEN = 'A'.repeat(43)
const SCOPE = 'scope-of-the-birthday'
const KEY_PATTERN = /^[0-9A-HJKMNP-TV-Z]{10}$/

const thing = (name: string, extra: Record<string, unknown> = {}) => ({
  name,
  status: 'wanted',
  note: null,
  price: null,
  photo_url: null,
  photo_large_url: null,
  link: null,
  ref: `ref-${name}`,
  reservable: true,
  wanted: 1,
  reserved: 0,
  mine: null,
  ...extra,
})
const page = (things: ReturnType<typeof thing>[], mode = 'shown') => ({
  name: 'Birthday',
  description: null,
  kind: 'static',
  view: 'cards',
  truncated: false,
  reservations: mode,
  visitor_scope: SCOPE,
  things,
})
const failure = (status: number, code: string) =>
  new ApiError(new Response(null, { status }), 'No', { detail: { code } }, 'PUT')

let wrapper: ReturnType<typeof mount> | undefined

async function open(path = `/l/${TOKEN}`) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/l/:token', component: PublicListView }],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const tile = (name: string) =>
  [...document.querySelectorAll<HTMLElement>('.t-tile')].find(
    (one) => one.querySelector('.t-tile__name')?.textContent?.trim() === name,
  )
const dialogButton = (label: string) => {
  const dialogs = document.querySelectorAll('dialog[open]')
  return [...(dialogs[dialogs.length - 1]?.querySelectorAll('button') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )
}
const pageButton = (label: string) =>
  [...document.querySelectorAll('button')].find((one) => one.textContent?.trim() === label)
const dialogText = () => document.querySelector('dialog[open]')?.textContent ?? ''
async function click(element: Element | undefined) {
  expect(element, 'the control is there').toBeTruthy()
  ;(element as HTMLElement).click()
  await flushPromises()
}
const keptKeys = () => JSON.parse(localStorage.getItem('thinginator.visitor-keys') ?? '{}')
// A key this browser already keeps for the list, as a visit before this one left it.
function keepKept() {
  localStorage.setItem('thinginator.visitor-keys', JSON.stringify({ [SCOPE]: 'KEPT000000' }))
  localStorage.setItem('thinginator.visitor-scopes', JSON.stringify({ [TOKEN]: SCOPE }))
}

beforeEach(() => {
  localStorage.clear()
  window.history.replaceState(null, '', '/')
})
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
  for (const meta of document.head.querySelectorAll('meta')) meta.remove()
})

describe('recovery codes', () => {
  it('are ten Crockford characters, read back however they are typed', () => {
    const key = newVisitorKey()
    expect(key).toMatch(KEY_PATTERN)
    expect(formatCode('ABCDEFGHJK')).toBe('ABCD-EFGH-JK')
    expect(parseCode(' abcd-efgh-jk ')).toBe('ABCDEFGHJK')
    expect(parseCode('0O1I-L234-56')).toBe('0011123456')
    expect(parseCode('ABCD-EFGH-J')).toBeNull()
    expect(parseCode('ABCD-EFGH-JU')).toBeNull()
  })

  it('travel in the fragment of the list address, never in its path or query', () => {
    const link = recoveryLink(`https://things.example/l/${TOKEN}`, 'ABCDEFGHJK')
    const url = new URL(link)
    expect(`${url.origin}${url.pathname}${url.search}`).toBe(`https://things.example/l/${TOKEN}`)
    expect(url.hash).toBe('#r=ABCD-EFGH-JK')
    expect(codeInFragment(url.hash)).toBe('ABCDEFGHJK')
    expect(codeInFragment('#other')).toBeNull()
  })
})

describe('reserving on a public list', () => {
  it('makes the list key once and sends the same one for every reservation after', async () => {
    api.publicList.mockResolvedValue(page([thing('Drill'), thing('Lamp')]))
    api.reserve.mockImplementation(async (_token: string, ref: string) => ({
      ref,
      reservable: true,
      wanted: 1,
      reserved: 1,
      mine: 1,
    }))
    await open()
    expect(api.publicList).toHaveBeenLastCalledWith(TOKEN)

    await click(tile('Drill'))
    await click(dialogButton('Reserve'))
    const first = api.reserve.mock.calls[0]
    expect(first?.slice(0, 2)).toEqual([TOKEN, 'ref-Drill'])
    expect(first?.[2]).toMatch(KEY_PATTERN)
    expect(first?.[3]).toEqual({ count: 1, name: null })
    expect(keptKeys()).toEqual({ [SCOPE]: first?.[2] })
    expect(document.querySelector('dialog[open] [data-testid="recovery-code"]')?.textContent).toBe(
      formatCode(String(first?.[2])),
    )

    // Escape on a native dialog: the browser fires `cancel` on it.
    document.querySelector('dialog[open]')?.dispatchEvent(new Event('cancel', { cancelable: true }))
    await flushPromises()
    await click(tile('Lamp'))
    expect(
      document.querySelector('dialog[open] [data-testid="recovery-code"]'),
      'shown open once',
    ).toBeNull()
    await click(dialogButton('Reserve'))
    expect(api.reserve.mock.calls[1]?.[2]).toBe(first?.[2])
    expect(Object.keys(keptKeys())).toEqual([SCOPE])
  })

  it('reads the list with the kept key, and shows what the server says is reserved', async () => {
    localStorage.setItem('thinginator.visitor-scopes', JSON.stringify({ [TOKEN]: SCOPE }))
    localStorage.setItem('thinginator.visitor-keys', JSON.stringify({ [SCOPE]: 'ABCDEFGHJK' }))
    api.publicList.mockResolvedValue(
      page([
        thing('Drill', { reserved: 1, mine: 1 }),
        thing('Lamps', { wanted: 4, reserved: 2, mine: 0 }),
        thing('Kettle', { reserved: 1, mine: 0 }),
      ]),
    )
    await open()

    expect(api.publicList).toHaveBeenCalledWith(TOKEN, {
      headers: { 'X-Visitor-Key': 'ABCDEFGHJK' },
    })
    expect(tile('Drill')?.textContent).toContain('Reserved by you')
    expect(tile('Lamps')?.textContent).toContain('2 of 4 reserved')
    expect(tile('Kettle')?.textContent).toContain('Reserved')
    expect(document.body.textContent).toContain('You reserved one thing here.')

    await click(tile('Kettle'))
    expect(dialogText()).toContain('Already reserved')
    expect(dialogButton('Reserve')).toBeUndefined()
  })

  it('takes back its own reservation and forgets a key that holds nothing', async () => {
    localStorage.setItem('thinginator.visitor-scopes', JSON.stringify({ [TOKEN]: SCOPE }))
    localStorage.setItem('thinginator.visitor-keys', JSON.stringify({ [SCOPE]: 'ABCDEFGHJK' }))
    api.publicList.mockResolvedValue(page([thing('Drill', { reserved: 1, mine: 1 })]))
    api.unreserve.mockResolvedValue(undefined)
    await open()

    await click(tile('Drill'))
    expect(dialogText()).toContain('Reserved by you')
    await click(dialogButton('Undo'))
    expect(api.unreserve).toHaveBeenCalledWith(TOKEN, 'ref-Drill', 'ABCDEFGHJK')
    expect(dialogButton('Reserve')).toBeTruthy()
    expect(keptKeys()).toEqual({})
  })

  it('a reservation whose answer was lost, but which arrived, is this visitor’s, with Undo and its code', async () => {
    // It reached the server; the answer did not come back (a phone leaving wifi).
    api.publicList
      .mockResolvedValueOnce(page([thing('Drill')]))
      .mockResolvedValue(page([thing('Drill', { reserved: 1, mine: 1 })]))
    api.reserve.mockRejectedValue(new TypeError('Failed to fetch'))
    await open()

    await click(tile('Drill'))
    await click(dialogButton('Reserve'))
    const sent = api.reserve.mock.calls[0]?.[2]
    expect(sent).toMatch(KEY_PATTERN)
    expect(keptKeys()[SCOPE]).toBe(sent)
    expect(api.publicList).toHaveBeenLastCalledWith(TOKEN, { headers: { 'X-Visitor-Key': sent } })
    expect(dialogText()).toContain('Reserved by you')
    expect(dialogText()).not.toContain('That did not work')
    expect(dialogButton('Undo')).toBeTruthy()
  })

  it('a reservation that did not arrive says so, and is sent again with the same key', async () => {
    api.publicList.mockResolvedValue(page([thing('Drill', { mine: 0 })]))
    api.reserve.mockRejectedValue(new TypeError('Failed to fetch'))
    await open()

    await click(tile('Drill'))
    await click(dialogButton('Reserve'))
    expect(dialogText()).toContain('That did not work')
    await click(dialogButton('Reserve'))
    const keys = api.reserve.mock.calls.map((call) => call[2])
    expect(keys).toHaveLength(2)
    expect(keys[1]).toBe(keys[0])
  })

  it('with no connection to read the list again it says the Thing may be reserved already', async () => {
    api.publicList
      .mockResolvedValueOnce(page([thing('Drill')]))
      .mockRejectedValue(new TypeError('Failed to fetch'))
    api.reserve.mockRejectedValue(new TypeError('Failed to fetch'))
    await open()

    await click(tile('Drill'))
    await click(dialogButton('Reserve'))
    expect(dialogText()).toContain('it may be reserved by you already')
    expect(keptKeys()[SCOPE]).toBe(api.reserve.mock.calls[0]?.[2])
  })

  it('says someone else was quicker, shows the list again, and keeps no key it made', async () => {
    api.publicList
      .mockResolvedValueOnce(page([thing('Drill')]))
      .mockResolvedValue(page([thing('Drill', { reserved: 1, mine: null })]))
    api.reserve.mockRejectedValue(failure(409, 'reservation.full'))
    await open()

    await click(tile('Drill'))
    await click(dialogButton('Reserve'))
    expect(dialogText()).toContain('Someone else reserved this meanwhile.')
    expect(dialogText()).toContain('Already reserved')
    expect(api.publicList).toHaveBeenCalledTimes(2)
    expect(keptKeys()).toEqual({})
  })

  it('keeps a key it already had when a reservation fails, though the page shows none of its own', async () => {
    keepKept()
    api.publicList.mockResolvedValue(page([thing('Drill')]))
    api.reserve.mockRejectedValue(failure(429, 'rate_limited'))
    await open()

    await click(tile('Drill'))
    await click(dialogButton('Reserve'))
    expect(api.reserve).toHaveBeenCalledWith(TOKEN, 'ref-Drill', 'KEPT000000', expect.anything())
    expect(dialogText()).toContain('Too many tries from here.')
    expect(keptKeys()).toEqual({ [SCOPE]: 'KEPT000000' })
  })

  it('asks a name and how many in shown mode, and tells the owner sees it', async () => {
    api.publicList.mockResolvedValue(page([thing('Lamps', { wanted: 4, reserved: 1 })]))
    await open()
    await click(tile('Lamps'))
    expect(dialogText()).toContain("The list's owner sees what's reserved")
    expect(
      document.querySelector('dialog[open] input[aria-label="Your name (optional)"]'),
    ).toBeTruthy()
    expect(dialogText()).toContain('How many')
  })

  it('asks no name in surprise mode and says the owner will not see it', async () => {
    api.publicList.mockResolvedValue(page([thing('Drill')], 'surprise'))
    await open()
    await click(tile('Drill'))
    expect(dialogText()).toContain("The list's owner doesn't see who reserved it")
    expect(
      document.querySelector('dialog[open] input[aria-label="Your name (optional)"]'),
    ).toBeNull()
  })

  it('offers nothing to reserve on a list that takes no reservations', async () => {
    api.publicList.mockResolvedValue({
      ...page(
        [thing('Drill', { ref: null, reservable: false, wanted: null, reserved: null })],
        'off',
      ),
      visitor_scope: null,
    })
    await open()
    await click(tile('Drill'))
    expect(document.querySelector('[data-testid="reserve-box"]')).toBeNull()
    expect(pageButton('Enter code')).toBeUndefined()
  })
})

describe('a link that no longer works', () => {
  it('says so under the product name, and leads on to Thinginator3000', async () => {
    api.publicList.mockRejectedValue(failure(404, 'list.share_not_found'))
    await open()

    const heading = document.querySelector('h1')
    expect(heading?.textContent?.trim()).toBe("This link doesn't work anymore")
    // Whose link it was: the product's name over it, as on the sign-in page.
    expect(document.body.textContent).toContain('Thinginator')
    expect(document.body.textContent).toContain('Ask whoever sent it for a new link.')
    const onward = [...document.querySelectorAll('a')].find(
      (link) => link.textContent?.trim() === 'Go to Thinginator3000',
    )
    expect(onward?.getAttribute('href')).toBe('/')
  })
})

describe('the reserve hint', () => {
  // The hint and its button head the card the things are in, in cards as in rows.
  const hintRow = () =>
    [...document.querySelectorAll('.ik-card')].find(
      (card) =>
        card.textContent?.includes('Drill') &&
        card.textContent?.includes('Open a thing to reserve it.'),
    )

  it.each([['cards'], ['rows']])(
    'says how to reserve over the things in %s, and Enter code asks for the code',
    async (view) => {
      api.publicList.mockResolvedValue({ ...page([thing('Drill')]), view })
      await open()

      expect(hintRow(), 'the hint is in the card with the things').toBeTruthy()
      expect(pageButton('My code')).toBeUndefined()
      await click(pageButton('Enter code'))
      expect(
        document.querySelector('dialog[open] input[aria-label="Code for this list"]'),
      ).toBeTruthy()
    },
  )

  it('offers My code instead once this browser holds a reservation, and My code shows it', async () => {
    keepKept()
    api.publicList.mockResolvedValue(
      page([thing('Drill', { reserved: 1, mine: 1 }), thing('Lamps', { reserved: 1, mine: 1 })]),
    )
    await open()

    expect(document.body.textContent).toContain('You reserved 2 things here.')
    expect(document.body.textContent).not.toContain('Open a thing to reserve it.')
    expect(pageButton('Enter code')).toBeUndefined()
    await click(pageButton('My code'))
    expect(dialogText()).toContain('Your code for this list')
    expect(dialogText()).toContain(formatCode('KEPT000000'))
  })
})

describe('restoring by code', () => {
  it('brings a typed code’s reservations to this browser and keeps its key', async () => {
    api.publicList.mockResolvedValue(page([thing('Drill', { reserved: 1 })]))
    api.restoreReservations.mockResolvedValue(page([thing('Drill', { reserved: 1, mine: 1 })]))
    await open()

    await click(pageButton('Enter code'))
    const input = document.querySelector<HTMLInputElement>(
      'dialog[open] input[aria-label="Code for this list"]',
    )
    input!.value = 'abcd-efgh-jk'
    input!.dispatchEvent(new Event('input'))
    await flushPromises()
    await click(dialogButton('Restore'))

    expect(api.restoreReservations).toHaveBeenCalledWith(TOKEN, 'ABCDEFGHJK')
    expect(keptKeys()).toEqual({ [SCOPE]: 'ABCDEFGHJK' })
    expect(tile('Drill')?.textContent).toContain('Reserved by you')
    expect(document.body.textContent).toContain('Your reservations on this list are back')
  })

  it('keeps its own key and uses no other code while the page cannot show the key is empty', async () => {
    keepKept()
    api.publicList.mockResolvedValue({ ...page([thing('Drill', { mine: 0 })]), truncated: true })
    await open()

    await click(pageButton('Enter code'))
    const input = document.querySelector<HTMLInputElement>(
      'dialog[open] input[aria-label="Code for this list"]',
    )
    input!.value = 'abcd-efgh-jk'
    input!.dispatchEvent(new Event('input'))
    await flushPromises()
    await click(dialogButton('Restore'))

    expect(api.restoreReservations).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain(
      'This browser may still hold reservations of its own',
    )
    expect(keptKeys()).toEqual({ [SCOPE]: 'KEPT000000' })
  })

  it('says only that a wrong code has no reservations, and keeps nothing', async () => {
    api.publicList.mockResolvedValue(page([thing('Drill')]))
    api.restoreReservations.mockRejectedValue(failure(404, 'reservation.code_unknown'))
    await open()

    await click(pageButton('Enter code'))
    const input = document.querySelector<HTMLInputElement>(
      'dialog[open] input[aria-label="Code for this list"]',
    )
    input!.value = 'ZZZZ-ZZZZ-ZZ'
    input!.dispatchEvent(new Event('input'))
    await flushPromises()
    await click(dialogButton('Restore'))

    expect(dialogText()).toContain('No reservations for this code on this list.')
    expect(keptKeys()).toEqual({})
  })

  it('reads a recovery link’s code and takes it out of the address at once', async () => {
    window.history.replaceState(null, '', `/l/${TOKEN}#r=ABCD-EFGH-JK`)
    api.publicList.mockResolvedValue(page([thing('Drill', { reserved: 1 })]))
    api.restoreReservations.mockResolvedValue(page([thing('Drill', { reserved: 1, mine: 1 })]))
    await open()

    expect(window.location.hash).toBe('')
    expect(window.location.pathname).toBe(`/l/${TOKEN}`)
    expect(api.restoreReservations).toHaveBeenCalledWith(TOKEN, 'ABCDEFGHJK')
    expect(keptKeys()).toEqual({ [SCOPE]: 'ABCDEFGHJK' })
  })

  it('opens the list from a recovery link cut mid-escape, and takes the broken code out of the address', async () => {
    window.history.replaceState(null, '', `/l/${TOKEN}#r=ABCD-EFGH-J%`)
    api.publicList.mockResolvedValue(page([thing('Drill')]))
    await open()

    expect(tile('Drill'), 'the list is shown').toBeTruthy()
    expect(window.location.hash).toBe('')
    expect(api.restoreReservations).not.toHaveBeenCalled()
  })
})

describe("the owner's reservations setting", () => {
  beforeEach(() => {
    workspaceStore.sync({
      workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
      default_workspace_id: 'w1',
    })
    api.listShare.mockResolvedValue({
      path: `/l/${TOKEN}`,
      created_at: '2026-11-16T18:00:00Z',
      last_viewed_at: null,
    })
  })

  async function share(reservations: string) {
    wrapper = mount(
      {
        render: () => [
          h(ShareListModal, { show: true, list: { ...WISHLIST, reservations } }),
          h(ConfirmHost),
        ],
      },
      { global: { plugins: [createPinia()] }, attachTo: document.body },
    )
    await flushPromises()
  }

  it('turns reservations on for a static list', async () => {
    api.listReservations.mockResolvedValue({ reservations: 'off', total: 0, items: null })
    api.updateList.mockResolvedValue({ ...WISHLIST, reservations: 'shown' })
    await share('off')

    const radio = [...document.querySelectorAll('dialog[open] .ik-radio')]
      .find((one) => one.querySelector('.ik-radio__label')?.textContent?.trim() === 'Show me')
      ?.querySelector<HTMLInputElement>('input')
    expect(radio).toBeTruthy()
    radio!.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(api.updateList).toHaveBeenCalledWith(WISHLIST.id, { reservations: 'shown' })
  })

  it('shows only how many in surprise mode, says the link still shows them, and clears all', async () => {
    api.listReservations
      .mockResolvedValueOnce({ reservations: 'surprise', total: 3, items: null })
      .mockResolvedValue({ reservations: 'surprise', total: 0, items: null })
    api.clearReservations.mockResolvedValue(undefined)
    await share('surprise')

    expect(dialogText()).toContain('3 things reserved')
    expect(dialogText()).toContain(
      'Opening your own link still shows which things are reserved. If you switch to Show me later,',
    )
    await click(dialogButton('Clear all'))
    await click(dialogButton('Clear all'))
    expect(api.clearReservations).toHaveBeenCalledWith(WISHLIST.id)
  })
})
