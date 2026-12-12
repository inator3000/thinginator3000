// A Thing's header on a phone: the title's row holds only the Edit mode switch
// and the ⋮. Move and Edit are rows of the ⋮ there, and each still opens its
// dialog; on a wider screen they stay buttons beside the ⋮, which has no Edit.
// A viewer on a phone gets no switch, no ⋮ and no Edit.
import { clearToasts } from '@inator3000/ui-kit/v2'
import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  thingLists: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  places: vi.fn(async () => ({ items: [] })),
  placesTree: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { asRole, inWorkspaceAs } from './workspace-role'
import { byLabel, openThingPage, thing } from './thing-page-support'

inWorkspaceAs('owner')

let wrapper: Awaited<ReturnType<typeof openThingPage>> | undefined

/** The screen is a phone's: 767px and narrower match. */
function onPhone() {
  const real = window.matchMedia.bind(window)
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) =>
    query === '(max-width: 767px)'
      ? Object.create(real(query), {
          matches: { value: true },
          addEventListener: { value: () => {} },
          removeEventListener: { value: () => {} },
        })
      : real(query),
  )
}

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.restoreAllMocks()
  clearToasts()
  document.body.innerHTML = ''
  localStorage.clear()
})

async function open() {
  const shown = thing()
  wrapper = await openThingPage(api, () => shown)
}

async function press(node: Element | null | undefined) {
  if (!(node instanceof HTMLElement)) throw new Error('no such control')
  node.click()
  await flushPromises()
}

const rows = () => [...document.body.querySelectorAll<HTMLElement>('[role="menuitem"]')]
const rowText = (node: HTMLElement) => node.textContent?.trim() ?? ''

/** The ⋮'s rows, opened. */
async function menuRows(): Promise<string[]> {
  await press(byLabel('Thing actions'))
  return rows().map(rowText)
}

async function choose(label: string) {
  await press(byLabel('Thing actions'))
  await press(rows().find((node) => rowText(node) === label))
}

/** The header's own controls, by their names: not the rows of its ⋮'s menu or sheet. */
function headerControls(): string[] {
  const actions = document.body.querySelector('.t-head__actions')
  return [...(actions?.querySelectorAll('button, [role="switch"]') ?? [])]
    .filter((node) => !node.closest('[role="menu"], [role="dialog"], dialog'))
    .map((node) => node.getAttribute('aria-label') ?? node.textContent?.trim() ?? '')
}

// The kit's v2 Modal keeps a closed dialog in the DOM: only an open one counts.
const openDialog = () => document.body.querySelector('dialog.ik-modal[open]')

describe('the header of an editor on a phone', () => {
  beforeEach(onPhone)

  it('has only the Edit mode switch and the ⋮ on the title row', async () => {
    await open()
    expect(headerControls()).toEqual(['Edit mode', 'Thing actions'])
  })

  it('has Edit first in the ⋮, and Move to', async () => {
    await open()
    const shown = await menuRows()
    expect(shown[0]).toBe('Edit')
    expect(shown).toContain('Move to')
    expect(shown.filter((one) => one === 'Edit')).toHaveLength(1)
  })

  it('opens the edit form from the ⋮', async () => {
    await open()
    await choose('Edit')
    await vi.waitFor(() => expect(document.body.textContent).toContain('Edit Lamp'))
  })

  it('opens the Move dialog from the ⋮', async () => {
    await open()
    expect(openDialog()).toBeNull()
    await choose('Move to')
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('Move Lamp'))
  })
})

describe('the header of an editor on a wide screen', () => {
  it('keeps Move and Edit as buttons beside the ⋮, and no Edit in the ⋮', async () => {
    await open()
    expect(headerControls()).toEqual(['Edit mode', 'Move to', 'Edit', 'Thing actions'])
    expect(await menuRows()).not.toContain('Edit')
  })
})

describe('the header of a viewer on a phone', () => {
  beforeEach(() => {
    asRole('viewer')
    onPhone()
  })

  it('has no switch and no Edit: only the ⋮, for the QR code', async () => {
    await open()
    expect(headerControls()).toEqual(['Thing actions'])
    expect(byLabel('Edit')).toBeNull()
  })
})
