// Blank labels on the Labels page: Add blank puts entries in To print with
// a free code each and `____` for the name, never a code a Thing has or the
// list has, shown before they are added; they are remembered and asked about
// with the rest, removed like a Thing's. A print of them raises the
// workspace's Add blank code on the server, so no device prints them again;
// Things still take them (print blanks, then add Things, each taking the
// next printed code).
import { ApiError } from '@inator/ui-kit/api'
import { clearToasts, Toaster } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  blankNextAssetId: vi.fn(),
  freeAssetIds: vi.fn(),
  blanksPrinted: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import { assetLabel, MAX_ASSET_ID } from '../../src/lib/assetIds'
import { MAX_LABELS } from '../../src/lib/labelPicks'
import LabelsView from '../../src/views/things/LabelsView.vue'

const id = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
const code = (n: number) => `000-${String(n).padStart(3, '0')}`
const thing = (n: number) => ({
  id: id(n),
  name: `Thing ${n}`,
  asset_label: code(n),
  path: [],
  is_place: false,
  cover: null,
})
const KEY = 'thinginator.labels.queue.7'
const remembered = () => JSON.parse(localStorage.getItem(KEY) ?? 'null')
const notFound = () =>
  new ApiError(new Response(null, { status: 404 }), 'Not Found', { detail: 'Thing not found' })
// The server: the codes Things hold, and the highest printed on a blank
// label; Add blank's code is past both.
let held = new Set<number>()
let printed = 0
/** The free codes asked for, by `start` and `count`. */
const asked: [number, number][] = []

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>
beforeEach(() => {
  held = new Set([1, 2, 3, 5, 40])
  api.getThing.mockImplementation(async (one: string) => {
    if (!/^[0-9a-f-]{36}$/.test(one)) throw notFound()
    return thing(Number(one.slice(-12)))
  })
  printed = 0
  asked.length = 0
  api.blankNextAssetId.mockImplementation(async () => {
    const next = Math.max(printed, ...held) + 1
    return { asset_id: next, asset_label: code(next) }
  })
  api.freeAssetIds.mockImplementation(async (start: number, count: number) => {
    asked.push([start, count])
    const items = []
    for (let one = start; items.length < count; one++)
      if (!held.has(one)) items.push({ asset_id: one, asset_label: code(one) })
    return { items }
  })
  api.blanksPrinted.mockImplementation(async (through: number) => {
    printed = Math.max(printed, through)
    return api.blankNextAssetId()
  })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
  clearToasts()
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

async function labels(query: Record<string, string>, role = 'owner') {
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role }],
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
    { render: () => [h(RouterView), h(Toaster)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}
const rows = () => [...document.querySelectorAll('[aria-label="To print"] [role="listitem"]')]
const listed = () => rows().map((one) => one.querySelector('strong')?.textContent)
const codesListed = () => rows().map((one) => one.querySelector('.t-labels__code')?.textContent)
const button = (text: string, within: ParentNode = document) =>
  [...within.querySelectorAll('button')].find((one) => one.textContent?.trim() === text)
const dialog = () => document.querySelector('dialog[open][data-testid="labels-blanks"]')
const input = (label: string) =>
  [...dialog()!.querySelectorAll('.ik-field')]
    .find((one) => one.querySelector('.ik-field__label')?.textContent?.trim() === label)!
    .querySelector('input')!
async function type(label: string, value: string) {
  const one = input(label)
  one.value = value
  one.dispatchEvent(new Event('input', { bubbles: true }))
  one.dispatchEvent(new Event('change', { bubbles: true }))
  one.dispatchEvent(new Event('blur'))
  await flushPromises()
}
/** The codes the dialog says it will add, once it has found them. */
async function shown() {
  let said = ''
  await vi.waitFor(() => {
    said = dialog()!.querySelector('[data-testid="labels-blanks-codes"]')!.textContent!.trim()
  })
  return said
}
async function openBlanks() {
  button('Add blank')!.click()
  await flushPromises()
  expect(dialog()).not.toBeNull()
}
async function addBlanks(count: number, start?: string) {
  await openBlanks()
  await type('How many', String(count))
  if (start !== undefined) await type('First code', start)
  await shown()
  button(`Add ${count} blank label${count === 1 ? '' : 's'}`, dialog()!)!.click()
  await flushPromises()
}

it('adds blank labels after the Things, from the next free code, named ____, with no Thing made', async () => {
  await labels({ ids: id(1) })
  await openBlanks()
  expect(input('First code').value).toBe('000-041')
  await type('How many', '2')
  expect(await shown()).toBe('Codes 000-041, 000-042')
  button('Add 2 blank labels', dialog()!)!.click()
  await flushPromises()

  expect(dialog()).toBeNull()
  expect(listed()).toEqual(['Thing 1', '____', '____'])
  expect(codesListed()).toEqual(['000-001', '000-041', '000-042'])
  // A Thing's row opens it; a blank's opens nothing, and says it is blank.
  expect(rows()[0]!.querySelector('a')?.getAttribute('href')).toBe(`/things/${id(1)}`)
  expect(rows()[1]!.querySelector('a')).toBeNull()
  expect(rows()[1]!.textContent).toContain('Blank label')
  expect(document.querySelector('[data-testid="labels-print"]')!.textContent).toContain(
    'Print 3 labels',
  )
  expect(api.getThing).not.toHaveBeenCalledWith(expect.stringContaining('blank'))
})

it('skips the codes Things hold and those already in the list, from a first code typed', async () => {
  await labels({ ids: id(1) })
  await addBlanks(1, '4')
  expect(codesListed()).toEqual(['000-001', '000-004'])

  await openBlanks()
  await type('How many', '4')
  await type('First code', '000-001')
  // 1, 2, 3 and 5 are Things', 4 is in the list already.
  expect(await shown()).toBe('Codes 000-006 – 000-009')
  await type('First code', '39')
  expect(await shown()).toBe('Codes 000-039, 000-041 – 000-043')
  await type('First code', 'abc')
  await vi.waitFor(() => expect(dialog()!.textContent).toContain('Type a code, like 000-042.'))
  expect(button('Add', dialog()!)!.disabled).toBe(true)
})

it('does not add the same code twice: the next ones go on past those in the list', async () => {
  await labels({})
  await addBlanks(2)
  await addBlanks(1)
  expect(codesListed()).toEqual(['000-041', '000-042', '000-043'])
})

it('remembers blank labels with the list, shows them again on /labels opened bare, and removes one', async () => {
  await labels({ ids: id(2) })
  await addBlanks(2)
  expect(remembered()).toHaveLength(3)
  wrapper!.unmount()
  wrapper = undefined
  document.body.innerHTML = ''

  await labels({})
  expect(listed()).toEqual(['Thing 2', '____', '____'])
  expect(codesListed()).toEqual(['000-002', '000-041', '000-042'])
  document
    .querySelector<HTMLButtonElement>('button[aria-label="Remove blank label 000-041"]')!
    .click()
  await flushPromises()
  expect(codesListed()).toEqual(['000-002', '000-042'])
  expect(remembered()).toHaveLength(2)
})

it('keeps blank labels when a set arrives: Keep leaves them, Add puts the set after them, Replace drops them', async () => {
  for (const [answer, expected] of [
    ['Keep', ['000-041', '000-042']],
    ['Add', ['000-041', '000-042', '000-003']],
    ['Replace', ['000-003']],
  ] as const) {
    await labels({})
    await addBlanks(2)
    wrapper!.unmount()
    document.body.innerHTML = ''

    await labels({ ids: id(3) })
    const asked = document.querySelector('dialog[open][data-testid="labels-arriving"]')!
    expect(asked.textContent).toContain('You already have 2 labels to print')
    button(answer, asked)!.click()
    await flushPromises()
    expect(codesListed()).toEqual(expected)
    wrapper!.unmount()
    wrapper = undefined
    document.body.innerHTML = ''
    localStorage.clear()
    printed = 0
  }
})

it('asks the server once for the codes the dialog says, the list\u2019s own asked for too and left out', async () => {
  await labels({ ids: id(1) })
  await addBlanks(2)
  asked.length = 0
  await openBlanks()
  await type('How many', '3')
  await type('First code', '000-041')
  // 41 and 42 are in the list: 3 + 2 asked for, those 2 left out.
  expect(await shown()).toBe('Codes 000-043 – 000-045')
  expect(asked.at(-1)).toEqual([41, 5])
})

async function otherDevice() {
  wrapper!.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
  await labels({})
  await openBlanks()
}
function printNow() {
  document.querySelector<HTMLButtonElement>('[data-testid="labels-print"]')!.click()
  return flushPromises()
}
const askedPrinted = () =>
  document.querySelector('dialog[open][data-testid="labels-blanks-printed"]')
/** Answers "Did the blank labels print?" after a sheets print. */
async function didPrint(answer: 'Yes' | 'No') {
  expect(askedPrinted()!.textContent).toContain('Did the blank labels print?')
  button(answer, askedPrinted()!)!.click()
  await flushPromises()
  expect(askedPrinted()).toBeNull()
}

it('saves nothing as blank labels are added: until they are printed another device offers the same codes', async () => {
  await labels({ ids: id(1) })
  await addBlanks(3)
  expect(codesListed()).toEqual(['000-001', '000-041', '000-042', '000-043'])
  expect(api.blanksPrinted).not.toHaveBeenCalled()
  await otherDevice()
  expect(input('First code').value).toBe('000-041')
})

it('prints blank labels on sheets and has the server start the next Add blank past them, on every device', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ ids: id(1), out: 'sheets' })
  await addBlanks(2)
  await printNow()
  expect(print).toHaveBeenCalled()
  expect(askedPrinted()!.textContent).toContain('Yes moves Add blank past 000-042 on every device')
  expect(api.blanksPrinted).not.toHaveBeenCalled()
  await didPrint('Yes')
  expect(api.blanksPrinted.mock.calls).toEqual([[42]])

  await otherDevice()
  expect(input('First code').value).toBe('000-043')
  expect(await shown()).toBe('Code 000-043')
})

it('saves nothing when a print has no blank label in it', async () => {
  vi.stubGlobal('print', vi.fn())
  await labels({ ids: id(1), out: 'sheets' })
  await printNow()
  expect(api.blanksPrinted).not.toHaveBeenCalled()
})

it('says so when the next blank code could not be saved after a print', async () => {
  vi.stubGlobal('print', vi.fn())
  api.blanksPrinted.mockRejectedValueOnce(
    new ApiError(new Response(null, { status: 503 }), 'Unavailable', { detail: 'Down' }),
  )
  await labels({ out: 'sheets' })
  await addBlanks(1)
  await printNow()
  await didPrint('Yes')
  await vi.waitFor(() =>
    expect(
      [...document.querySelectorAll('.ik-toast__text')].map((one) => one.textContent?.trim()),
    ).toEqual([
      'Printed, but the next blank code was not saved: The service is temporarily unavailable. Try again in a moment.',
    ]),
  )
  expect(codesListed()).toEqual(['000-041'])
})

it('says a first code typed below the default may already be on printed blank labels', async () => {
  printed = 45
  await labels({})
  await openBlanks()
  expect(input('First code').value).toBe('000-046')
  await shown()
  expect(dialog()!.querySelector('[data-testid="labels-blanks-below"]')).toBeNull()
  await type('First code', '000-041')
  expect(await shown()).toBe('Code 000-041')
  expect(dialog()!.querySelector('[data-testid="labels-blanks-below"]')!.textContent).toContain(
    'Codes below 000-046 may already be on blank labels printed before.',
  )
  // Still the user's choice: a reprint is added like any.
  button('Add 1 blank label', dialog()!)!.click()
  await flushPromises()
  expect(codesListed()).toEqual(['000-041'])
})

it('offers no Add blank to a viewer, who numbers no Things, and a viewer\u2019s print of a blank saves nothing', async () => {
  await labels({ ids: id(1) }, 'viewer')
  expect(listed()).toEqual(['Thing 1'])
  expect(button('Add blank')).toBeUndefined()
  wrapper!.unmount()
  document.body.innerHTML = ''
  localStorage.clear()

  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ ids: 'blank:41', out: 'sheets' }, 'viewer')
  expect(codesListed()).toEqual(['000-041'])
  await printNow()
  expect(print).toHaveBeenCalledOnce()
  // Its Yes would save nothing: not asked.
  expect(askedPrinted()).toBeNull()
  expect(api.blanksPrinted).not.toHaveBeenCalled()
})

const blanksOut = () => document.querySelector('dialog[open][data-testid="labels-blanks-out"]')

it('asks before printing blank labels another device printed since they were added: Leave them out, Print anyway or Cancel', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  for (const answer of ['Cancel', 'Leave them out', 'Print anyway'] as const) {
    printed = 0
    await labels({ ids: id(1), out: 'sheets' })
    await addBlanks(3)
    // Another device added 000-041 to 000-043 too and printed them.
    printed = 43
    await printNow()
    expect(print).not.toHaveBeenCalled()
    expect(blanksOut()!.textContent).toContain(
      "000-041 – 000-043 are below 000-044, the next blank code: they may already be on stickers printed before, on this or another device, or be a Thing's code.",
    )
    button(answer, blanksOut()!)!.click()
    await flushPromises()
    expect(blanksOut()).toBeNull()
    if (answer === 'Cancel') {
      expect(print).not.toHaveBeenCalled()
      expect(codesListed()).toEqual(['000-001', '000-041', '000-042', '000-043'])
    } else if (answer === 'Leave them out') {
      expect(print).toHaveBeenCalledOnce()
      expect(codesListed()).toEqual(['000-001'])
      // Nothing blank printed: nothing asked, nothing saved.
      expect(askedPrinted()).toBeNull()
      expect(api.blanksPrinted).not.toHaveBeenCalled()
    } else {
      expect(print).toHaveBeenCalledOnce()
      expect(codesListed()).toEqual(['000-001', '000-041', '000-042', '000-043'])
      await didPrint('Yes')
      expect(api.blanksPrinted.mock.calls).toEqual([[43]])
    }
    wrapper!.unmount()
    wrapper = undefined
    document.body.innerHTML = ''
    localStorage.clear()
    print.mockClear()
    api.blanksPrinted.mockClear()
  }
})

it('asks before printing a blank label whose code a Thing took since, and prints the rest when it is left out', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ out: 'sheets' })
  await addBlanks(2)
  held.add(41)
  await printNow()
  expect(blanksOut()!.textContent).toContain('000-041 is below 000-042, the next blank code')
  button('Leave it out', blanksOut()!)!.click()
  await flushPromises()
  expect(codesListed()).toEqual(['000-042'])
  expect(print).toHaveBeenCalledOnce()
  await didPrint('Yes')
  expect(api.blanksPrinted.mock.calls).toEqual([[42]])
})

it('saves nothing when the print dialog was canceled: No, Escape or the \u00d7 leave Add blank where it was', async () => {
  vi.stubGlobal('print', vi.fn())
  await labels({ out: 'sheets' })
  await addBlanks(2)
  await printNow()
  await didPrint('No')
  await printNow()
  askedPrinted()!.dispatchEvent(new Event('cancel', { cancelable: true }))
  await flushPromises()
  expect(askedPrinted()).toBeNull()
  expect(api.blanksPrinted).not.toHaveBeenCalled()
  // Print again: nothing asked about them, they never printed.
  await printNow()
  expect(blanksOut()).toBeNull()
  await didPrint('Yes')
  expect(api.blanksPrinted.mock.calls).toEqual([[42]])
})

it('asks about a blank typed below the next blank code (a reprint) as one that may be printed already, dropping nothing unasked', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ out: 'sheets' })
  // 4 is free of Things, below 000-041.
  await addBlanks(1, '4')
  await printNow()
  expect(blanksOut()!.textContent).toContain(
    '000-004 is below 000-041, the next blank code: it may already be on stickers printed before',
  )
  // No answer is the dialog's default action.
  for (const answer of ['Cancel', 'Leave it out', 'Print anyway'])
    expect(button(answer, blanksOut()!)!.classList.contains('ik-button--primary')).toBe(false)
  button('Print anyway', blanksOut()!)!.click()
  await flushPromises()
  expect(print).toHaveBeenCalledOnce()
  expect(codesListed()).toEqual(['000-004'])
})

it('checks once for a second click on Print while the check is out, and prints once', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ out: 'sheets' })
  await addBlanks(1)
  let answer = () => {}
  const real = api.blankNextAssetId.getMockImplementation()!
  api.blankNextAssetId.mockImplementationOnce(async () => {
    await new Promise<void>((done) => {
      answer = done
    })
    return real()
  })
  const printButton = document.querySelector<HTMLButtonElement>('[data-testid="labels-print"]')!
  printButton.click()
  await flushPromises()
  expect(printButton.disabled).toBe(true)
  printButton.click()
  await flushPromises()
  answer()
  await flushPromises()
  expect(print).toHaveBeenCalledOnce()
  // Once for Add blank's dialog, once for Print.
  expect(api.blankNextAssetId).toHaveBeenCalledTimes(2)
})

it('asks about every blank label when no code is left past them', async () => {
  vi.stubGlobal('print', vi.fn())
  await labels({ out: 'sheets' })
  await addBlanks(2)
  api.blankNextAssetId.mockResolvedValueOnce({ asset_id: null, asset_label: null })
  await printNow()
  expect(blanksOut()!.textContent).toContain('000-041, 000-042 are past the last code')
})

it('prints nothing when every label in the list is left out', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ out: 'sheets' })
  await addBlanks(2)
  printed = 42
  await printNow()
  button('Leave them out', blanksOut()!)!.click()
  await flushPromises()
  expect(codesListed()).toEqual([])
  expect(print).not.toHaveBeenCalled()
})

it('keeps what another tab changes while Print checks or asks: only the blanks left out go', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  const fromAnotherTab = async (ids: string[]) => {
    localStorage.setItem(KEY, JSON.stringify(ids))
    window.dispatchEvent(new StorageEvent('storage', { key: KEY }))
    await flushPromises()
  }
  for (const answer of ['Leave them out', 'Print anyway'] as const) {
    await labels({ ids: id(1), out: 'sheets' })
    await addBlanks(2)
    printed = 42
    await printNow()
    expect(blanksOut()).not.toBeNull()
    // Another tab adds Thing 5 while the question is open.
    await fromAnotherTab([id(1), 'blank:41', 'blank:42', id(5)])
    expect(listed()).toEqual(['Thing 1', '____', '____', 'Thing 5'])
    button(answer, blanksOut()!)!.click()
    await flushPromises()
    const kept =
      answer === 'Leave them out' ? [id(1), id(5)] : [id(1), 'blank:41', 'blank:42', id(5)]
    expect(remembered()).toEqual(kept)
    expect(listed()).toEqual(
      answer === 'Leave them out' ? ['Thing 1', 'Thing 5'] : ['Thing 1', '____', '____', 'Thing 5'],
    )
    wrapper!.unmount()
    wrapper = undefined
    document.body.innerHTML = ''
    localStorage.clear()
    printed = 0
  }

  // Another tab removes as many Things as blanks are left out, so the list
  // is as long as the answer's: the blank still goes.
  await labels({ ids: [id(1), id(2)].join(','), out: 'sheets' })
  await addBlanks(1)
  printed = 41
  await printNow()
  await fromAnotherTab([id(1), 'blank:41'])
  button('Leave it out', blanksOut()!)!.click()
  await flushPromises()
  expect(remembered()).toEqual([id(1)])
  expect(listed()).toEqual(['Thing 1'])
  expect(print).toHaveBeenCalled()
  expect(askedPrinted()).toBeNull()
  wrapper!.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
  printed = 0

  // No question: another tab removes Thing 1 while the check is out.
  await labels({ ids: [id(1), id(2)].join(','), out: 'sheets' })
  await addBlanks(1)
  let answer = () => {}
  const real = api.blankNextAssetId.getMockImplementation()!
  api.blankNextAssetId.mockImplementationOnce(async () => {
    await new Promise<void>((done) => {
      answer = done
    })
    return real()
  })
  document.querySelector<HTMLButtonElement>('[data-testid="labels-print"]')!.click()
  await flushPromises()
  await fromAnotherTab([id(2), 'blank:41'])
  answer()
  await flushPromises()
  expect(remembered()).toEqual([id(2), 'blank:41'])
  expect(listed()).toEqual(['Thing 2', '____'])
})

it('prints nothing when the blank labels could not be checked, and says so', async () => {
  const print = vi.fn()
  vi.stubGlobal('print', print)
  await labels({ out: 'sheets' })
  await addBlanks(1)
  api.blankNextAssetId.mockRejectedValueOnce(
    new ApiError(new Response(null, { status: 503 }), 'Unavailable', { detail: 'Down' }),
  )
  await printNow()
  expect(print).not.toHaveBeenCalled()
  await vi.waitFor(() =>
    expect(
      [...document.querySelectorAll('.ik-toast__text')].map((one) => one.textContent?.trim()),
    ).toEqual([
      'Could not check the blank labels: The service is temporarily unavailable. Try again in a moment.',
    ]),
  )
})

it('warns before a first code past the next blank code: Add blank skips the codes between for good once they print', async () => {
  await labels({})
  await openBlanks()
  await shown()
  expect(dialog()!.querySelector('[data-testid="labels-blanks-past"]')).toBeNull()
  await type('First code', '000-050')
  expect(await shown()).toBe('Code 000-050')
  expect(dialog()!.querySelector('[data-testid="labels-blanks-past"]')!.textContent).toContain(
    '000-041 is the next blank code. Once these are printed, Add blank starts past them for good',
  )
  expect(dialog()!.querySelector('[data-testid="labels-blanks-below"]')).toBeNull()
})

it('shows the codes for the first code typed last, though an answer for one typed before comes after it', async () => {
  await labels({})
  await openBlanks()
  await shown()
  const fast = api.freeAssetIds.getMockImplementation()!
  api.freeAssetIds.mockImplementation(async (start: number, count: number) => {
    if (start === 1) await new Promise((done) => setTimeout(done, 400))
    return fast(start, count)
  })
  await type('First code', '1')
  // Its request is out, and slow; then another code.
  await new Promise((done) => setTimeout(done, 300))
  await type('First code', '39')
  expect(await shown()).toBe('Code 000-039')
  await new Promise((done) => setTimeout(done, 400))
  await flushPromises()
  expect(await shown()).toBe('Code 000-039')
})

// "How many": 1 up to what fits in To print (it holds MAX_LABELS). More is
// said in the field and stays as typed, never quietly brought down.
const countError = () =>
  input('How many').closest('.ik-field')!.querySelector('.ik-field__error')?.textContent?.trim() ??
  ''
const addButton = () =>
  [...dialog()!.querySelectorAll('button')].find((one) =>
    one.textContent?.trim().startsWith('Add'),
  )!

it('says the most in the field for a count past it, disables Add and shows no codes', async () => {
  await labels({})
  await openBlanks()
  asked.length = 0
  await type('How many', '843')
  expect(input('How many').value).toBe('843')
  expect(countError()).toBe('At most 500: the list holds 500 labels.')
  expect(input('How many').getAttribute('aria-invalid')).toBe('true')
  expect(addButton().textContent!.trim()).toBe('Add')
  expect(addButton().disabled).toBe(true)
  expect(dialog()!.querySelector('[data-testid="labels-blanks-codes"]')).toBeNull()
  await new Promise((done) => setTimeout(done, 300))
  expect(asked).toEqual([])
})

it('takes exactly the most: 500 on an empty list, and ArrowUp stays there', async () => {
  await labels({})
  await openBlanks()
  await type('How many', '500')
  expect(countError()).toBe('')
  expect(await shown()).toBe('Codes 000-041 – 000-540')
  input('How many').dispatchEvent(
    new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true, cancelable: true }),
  )
  await flushPromises()
  expect(input('How many').value).toBe('500')
  expect(countError()).toBe('')
  button('Add 500 blank labels', dialog()!)!.click()
  await flushPromises()
  expect(document.querySelector('[data-testid="labels-print"]')!.textContent).toContain(
    'Print 500 labels',
  )
  expect(button('Add blank')!.disabled).toBe(true)
})

it('lowers the most by what the list already has', async () => {
  await labels({ ids: [id(1), id(2), id(3)].join(',') })
  expect(listed()).toHaveLength(3)
  await openBlanks()
  await type('How many', '498')
  expect(countError()).toBe('At most 497: the list holds 500 labels and has 3.')
  expect(addButton().disabled).toBe(true)
  await type('How many', '497')
  expect(countError()).toBe('')
  expect(await shown()).toBe('Codes 000-041 – 000-537')
  expect(button('Add 497 blank labels', dialog()!)!.disabled).toBe(false)
})

it('does not take a letter, a point, a minus or a fourth digit in How many', async () => {
  await labels({})
  await openBlanks()
  await type('How many', '12')
  for (const refused of ['12a', 'abc', '1.5', '-3', '1e3', '1200']) {
    await type('How many', refused)
    expect(input('How many').value, refused).toBe('12')
  }
  expect(await shown()).toBe('Codes 000-041 – 000-052')
  expect(button('Add 12 blank labels', dialog()!)!.disabled).toBe(false)
})

it('disables Add with a hint while How many is empty or 0', async () => {
  await labels({})
  await openBlanks()
  for (const nothing of ['', '0']) {
    await type('How many', nothing)
    expect(dialog()!.querySelector('[data-testid="labels-blanks-hint"]')!.textContent!.trim()).toBe(
      'Type how many, 1 to 500.',
    )
    expect(countError()).toBe('')
    expect(addButton().disabled).toBe(true)
    expect(dialog()!.querySelector('[data-testid="labels-blanks-codes"]')).toBeNull()
  }
})

it('says the most a first code near the end of the codes leaves, and adds no more than that', async () => {
  await labels({})
  await openBlanks()
  const first = MAX_ASSET_ID - 9
  await type('First code', assetLabel(first))
  await type('How many', '11')
  expect(countError()).toBe(`At most 10: no code comes after ${assetLabel(MAX_ASSET_ID)}.`)
  expect(addButton().disabled).toBe(true)
  expect(dialog()!.querySelector('[data-testid="labels-blanks-codes"]')).toBeNull()
  await type('How many', '10')
  expect(countError()).toBe('')
  expect(await shown()).toBe(`Codes ${assetLabel(first)} – ${assetLabel(MAX_ASSET_ID)}`)
  expect(button('Add 10 blank labels', dialog()!)!.disabled).toBe(false)
})

it('says so and keeps Add disabled when the server finds fewer free codes than asked', async () => {
  api.freeAssetIds.mockImplementation(async (start: number) => ({
    items: [0, 1, 2].map((one) => ({ asset_id: start + one, asset_label: code(start + one) })),
  }))
  await labels({})
  await openBlanks()
  await type('How many', '5')
  await vi.waitFor(() =>
    expect(dialog()!.querySelector('[role="alert"]')?.textContent).toContain(
      'Only 3 free codes from there.',
    ),
  )
  expect(addButton().disabled).toBe(true)
  addButton().click()
  await flushPromises()
  expect(rows()).toHaveLength(0)
})

it('says the list is full when another tab fills it while the dialog is open', async () => {
  await labels({})
  await openBlanks()
  await type('How many', '2')
  expect(await shown()).toBe('Codes 000-041, 000-042')
  const full = Array.from({ length: MAX_LABELS }, (_, at) => `blank:${1001 + at}`)
  localStorage.setItem(KEY, JSON.stringify(full))
  window.dispatchEvent(new StorageEvent('storage', { key: KEY }))
  await flushPromises()
  await vi.waitFor(() =>
    expect(countError()).toBe(`The list is full: it holds ${MAX_LABELS} labels.`),
  )
  expect(addButton().disabled).toBe(true)
  expect(dialog()!.querySelector('[data-testid="labels-blanks-codes"]')).toBeNull()
})
