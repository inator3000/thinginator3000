// A Thing's page by who looks at it. An owner or an editor gets the Edit mode
// switch, Move, Edit and the ⋮; Add class is in the ⋮ in either mode. A viewer
// reads the page: no switch, no Move, no Edit, no ⋮, no ⋮ on a document or
// a maintenance entry, and edit mode left on elsewhere does not open the
// cards to them. A Thing in a slot says which one among its chips; "not a
// SSD" there gives an editor the class in one tap (a choice when the slot
// takes more than one), and a viewer just reads it. In edit mode the
// quantity steps by one from its tile: shown at once, put back if refused.
// A Save the role refuses says so in plain words, in view and focused.
import { clearToasts } from '@inator3000/ui-kit/v2'
import { ApiError } from '@inator3000/ui-kit/api'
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
  applyClass: vi.fn(),
  updateThing: vi.fn(),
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
import { byLabel, LAMP, openThingPage, thing, thingPageRouter } from './thing-page-support'

inWorkspaceAs('owner')

let wrapper: Awaited<ReturnType<typeof openThingPage>> | undefined
let shown = thing()

beforeEach(() => {
  shown = thing()
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
  localStorage.clear()
})

async function open(overrides: Record<string, unknown> = {}, editMode = false) {
  shown = thing(overrides)
  if (editMode) localStorage.setItem('thinginator.editMode', 'on')
  wrapper = await openThingPage(api, () => shown)
}

async function press(node: Element | null | undefined) {
  if (!(node instanceof HTMLElement)) throw new Error('no such control')
  node.click()
  await flushPromises()
}

/** The ⋮'s rows, opened. */
async function menuRows(): Promise<string[]> {
  await press(byLabel('Thing actions'))
  return [...document.body.querySelectorAll('[role="menuitem"]')].map(
    (node) => node.textContent?.trim() ?? '',
  )
}

const readOnly = (status: number) =>
  new ApiError(
    new Response(null, { status }),
    'Workspace role does not permit this operation',
    {
      detail: {
        code: 'workspace_read_only',
        message: 'Workspace role does not permit this operation',
      },
    },
    'PATCH',
  )

describe('the header of an editor', () => {
  it('has the switch, Move, Edit and the ⋮, with Add class in it in either mode', async () => {
    await open()
    expect(byLabel('Edit mode')).not.toBeNull()
    expect(byLabel('Move to')).not.toBeNull()
    expect(byLabel('Edit')).not.toBeNull()
    expect(await menuRows()).toContain('Add class')
    wrapper?.unmount()
    document.body.innerHTML = ''

    await open({}, true)
    expect(await menuRows()).toContain('Add class')
  })
})

describe('the page of a viewer', () => {
  beforeEach(() => asRole('viewer'))

  it('offers no switch, no Move and no Edit; its ⋮ holds only the QR code', async () => {
    await open()
    expect(byLabel('Edit mode')).toBeNull()
    expect(byLabel('Move to')).toBeNull()
    expect(byLabel('Edit')).toBeNull()
    await press(byLabel('Thing actions'))
    const menu = document.getElementById(byLabel('Thing actions')!.getAttribute('aria-controls')!)!
    expect(
      [...menu.querySelectorAll('[role="menuitem"]')].map((node) => node.textContent?.trim()),
    ).toEqual(['QR / label'])
  })

  it('stays in view mode when edit mode was left on: no pencils, no empty fields to set', async () => {
    await open({ model: null }, true)
    expect(document.body.querySelector('[aria-label="Edit details"]')).toBeNull()
    expect(document.body.textContent).not.toContain('tap to set')
  })

  it('reads maintenance and history: no entry’s ⋮, no entry opened to edit, no bin', async () => {
    // With a mouse an editor's entries have a bin on hover; a viewer's none.
    const real = window.matchMedia.bind(window)
    vi.spyOn(window, 'matchMedia').mockImplementation((query: string) =>
      query === '(hover: hover)'
        ? Object.create(real(query), {
            matches: { value: true },
            addEventListener: { value: () => {} },
            removeEventListener: { value: () => {} },
          })
        : real(query),
    )
    api.maintenance.mockResolvedValue({
      items: [
        {
          id: 'm1',
          thing_id: LAMP,
          title: 'New bulb',
          notes: null,
          cost: null,
          currency: null,
          scheduled_on: '2026-12-01',
          done_on: null,
          created_at: '2026-11-01T00:00:00Z',
          updated_at: '2026-11-01T00:00:00Z',
        },
      ],
      spent: [],
      limit: 500,
    })
    api.thingEvents.mockResolvedValue({
      items: [
        {
          id: 'e1',
          thing_id: LAMP,
          event_type: 'created',
          payload: {},
          save_id: null,
          created_by_id: null,
          created_at: '2026-10-19T10:00:00Z',
        },
      ],
      next_cursor: null,
      has_more: false,
    })
    shown = thing()
    wrapper = await openThingPage(
      {
        ...api,
        maintenance: vi.fn(api.maintenance.getMockImplementation()),
        thingEvents: vi.fn(api.thingEvents.getMockImplementation()),
      } as never,
      () => shown,
    )
    expect(document.body.textContent).toContain('New bulb')
    expect(byLabel('New bulb actions')).toBeNull()
    const entry = [...document.body.querySelectorAll('.ik-row')].find((node) =>
      node.textContent?.includes('New bulb'),
    )
    expect(entry?.querySelector('button')).toBeNull()
    expect(document.body.textContent).toContain('Added')
    expect(byLabel('Delete entry')).toBeNull()
  })

  it('reads a document’s ⋮ as Open and Download only', async () => {
    api.documents.mockResolvedValue({
      items: [
        {
          id: 'd1',
          thing_id: LAMP,
          name: 'Manual.pdf',
          kind: 'manual',
          content_type: 'application/pdf',
          size_bytes: 1000,
          download_url: '/api/things/x/documents/d1/file',
          created_at: '2026-10-19T10:00:00Z',
        },
      ],
      limit: 50,
    })
    shown = thing({ documents_count: 1 })
    wrapper = await openThingPage(
      { ...api, documents: vi.fn(api.documents.getMockImplementation()) } as never,
      () => shown,
    )
    await press(byLabel('Manual.pdf actions'))
    const menu = document.getElementById(
      byLabel('Manual.pdf actions')!.getAttribute('aria-controls')!,
    )!
    const rows = [...menu.querySelectorAll('[role="menuitem"]')].map((node) =>
      node.textContent?.trim(),
    )
    expect(rows).toEqual(['Open', 'Download'])
  })
})

describe('a Thing in a slot', () => {
  const ssd = { id: 'c-ssd', name: 'SSD' }
  const hdd = { id: 'c-hdd', name: 'HDD' }
  const slot = (accepts: { id: string; name: string }[], off = true) => ({
    slot: {
      class_id: 'c-srv',
      class_name: 'Server',
      field_id: 'f-disk',
      field_name: 'Disk',
      accepts_classes: accepts,
      off_class: off,
    },
  })
  const chips = () =>
    [
      ...document.body.querySelectorAll(
        '.t-head__chips .ik-tone-chip, .t-head__chips [class*="chip"]',
      ),
    ]
      .map((node) => node.textContent?.trim())
      .filter(Boolean)

  /** The "not a …" chip as something to press: a button that is the chip itself. */
  const offChip = () =>
    [...document.body.querySelectorAll<HTMLButtonElement>('.t-head__chips button')].find((node) =>
      node.textContent?.includes('not a '),
    ) ?? null
  /** Buttons among the chips other than the chip itself: none, the chip is the control. */
  const extraFix = () =>
    [...document.body.querySelectorAll('.t-head__chips button')].filter(
      (node) => !node.textContent?.includes('not a '),
    )

  it('says which slot among its chips', async () => {
    await open(slot([ssd], false))
    expect(chips()).toContain('Fills Disk of its Server')
  })

  it('gives an editor the one class its slot asks for from "not a SSD"', async () => {
    api.applyClass.mockImplementation(async () => {
      shown = thing({ ...slot([ssd], false), classes: [ssd] })
      return structuredClone(shown)
    })
    await open(slot([ssd]))
    // The chip itself, its tooltip saying what a press does; no button beside it.
    expect(extraFix()).toEqual([])
    expect(offChip()?.title).toBe('Add SSD')
    await press(offChip())

    expect(api.applyClass).toHaveBeenCalledWith(LAMP, 'c-ssd')
    expect(document.body.textContent).not.toContain('not a SSD')
    expect(document.body.textContent).toContain('Lamp is a SSD now')
  })

  it('asks which when the slot takes more than one, and adds the one picked', async () => {
    api.applyClass.mockImplementation(async () => {
      shown = thing({ ...slot([ssd, hdd], false), classes: [hdd] })
      return structuredClone(shown)
    })
    await open(slot([ssd, hdd]))
    expect(extraFix()).toEqual([])
    expect(offChip()?.title).toBe('Pick a class to add')
    await press(offChip())
    expect(api.applyClass).not.toHaveBeenCalled()
    const dialog = document.body.querySelector('dialog[open]')
    expect(dialog?.textContent).toContain('SSD')
    const hddRow = [...(dialog?.querySelectorAll('.ik-row__main') ?? [])].find((node) =>
      node.textContent?.includes('HDD'),
    )
    await press(hddRow)

    expect(api.applyClass).toHaveBeenCalledWith(LAMP, 'c-hdd')
    await vi.waitFor(() => expect(document.body.querySelector('dialog[open]')).toBeNull())
  })

  it('says in plain words when the role refuses it', async () => {
    api.applyClass.mockRejectedValue(readOnly(403))
    await open(slot([ssd]))
    await press(offChip())
    expect(document.body.textContent).toContain('You can view this workspace but not edit it.')
  })

  it('shows a viewer the warning as a chip, nothing to press', async () => {
    asRole('viewer')
    await open(slot([ssd]))
    expect(offChip()).toBeNull()
    expect(extraFix()).toEqual([])
    expect(document.body.textContent).toContain('not a SSD')
  })
})

describe('the quantity in edit mode', () => {
  const value = () =>
    [...document.body.querySelectorAll('.t-spec')]
      .find((node) => node.querySelector('.t-spec__label')?.textContent === 'Quantity')
      ?.querySelector('.t-spec__value')
      ?.textContent?.trim()

  it('steps by one from its tile, shown at once and saved', async () => {
    let answer: (value: unknown) => void = () => {}
    api.updateThing.mockImplementation(
      (_id: string, patch: { quantity: number }) =>
        new Promise((done) => {
          answer = () => {
            shown = thing({ quantity: patch.quantity })
            done(structuredClone(shown))
          }
        }),
    )
    await open({ quantity: 2 }, true)
    await press(byLabel('One more'))

    expect(value()).toBe('×3')
    expect(api.updateThing).toHaveBeenCalledWith(LAMP, { quantity: 3 })
    answer(null)
    await flushPromises()
    expect(value()).toBe('×3')
  })

  it('sends one count at a time, and the last one pressed once the first is answered', async () => {
    const answers: Array<() => void> = []
    api.updateThing.mockImplementation(
      (_id: string, patch: { quantity: number }) =>
        new Promise((done) => {
          answers.push(() => {
            shown = thing({ quantity: patch.quantity })
            done(structuredClone(shown))
          })
        }),
    )
    await open({ quantity: 2 }, true)
    await press(byLabel('One more'))
    await press(byLabel('One more'))
    await press(byLabel('One more'))
    // Shown at once; only the first count is on its way.
    expect(value()).toBe('×5')
    expect(api.updateThing.mock.calls.map((call) => call[1])).toEqual([{ quantity: 3 }])

    answers.shift()?.()
    await flushPromises()
    // The presses made meanwhile: their last count, once.
    expect(api.updateThing.mock.calls.map((call) => call[1])).toEqual([
      { quantity: 3 },
      { quantity: 5 },
    ])
    expect(value()).toBe('×5')
    answers.shift()?.()
    await flushPromises()
    expect(value()).toBe('×5')
  })

  it('shows what the server holds when a later count is refused', async () => {
    let calls = 0
    let answerFirst: () => void = () => {}
    api.updateThing.mockImplementation((_id: string, patch: { quantity: number }) => {
      calls += 1
      if (calls === 1)
        return new Promise((done) => {
          answerFirst = () => {
            shown = thing({ quantity: patch.quantity })
            done(structuredClone(shown))
          }
        })
      return Promise.reject(readOnly(403))
    })
    await open({ quantity: 2 }, true)
    await press(byLabel('One more'))
    await press(byLabel('One more'))
    answerFirst()
    await flushPromises()

    // The first count is saved, the second refused: the page reads the server's 3.
    expect(value()).toBe('×3')
    expect(document.body.textContent).toContain('You can view this workspace but not edit it.')
    // The Thing on the page: no name before the words.
    expect(
      [...document.querySelectorAll('.ik-toast__text')].map((node) => node.textContent?.trim()),
    ).toContain('You can view this workspace but not edit it.')
  })

  it('sends a press on the next Thing while the last one’s count is on its way, and both counts', async () => {
    const DESK = '019f0000-0000-7000-8000-0000000000e9'
    const answers: Array<() => void> = []
    api.updateThing.mockImplementation(
      (id: string, patch: { quantity: number }) =>
        new Promise((done) => {
          answers.push(() => {
            const saved = { ...(id === shown.id ? shown : thing({ id })), quantity: patch.quantity }
            if (id === shown.id) shown = saved
            done(structuredClone(saved))
          })
        }),
    )
    await open({ quantity: 2 }, true)
    await press(byLabel('One more'))
    await press(byLabel('One more'))
    shown = thing({ id: DESK, name: 'Desk', quantity: 5 })
    await thingPageRouter().push(`/things/${DESK}`)
    await flushPromises()
    await press(byLabel('One more'))

    expect(value()).toBe('×6')
    // Desk's count goes at once, not after Lamp's answer.
    expect(api.updateThing.mock.calls).toEqual([
      [LAMP, { quantity: 3 }],
      [DESK, { quantity: 6 }],
    ])
    answers.shift()?.()
    await flushPromises()
    // Lamp's last press, made before the page left it, is sent too.
    expect(api.updateThing.mock.calls.at(-1)).toEqual([LAMP, { quantity: 4 }])
    for (const answer of answers.splice(0)) answer()
    await flushPromises()
    expect(value()).toBe('×6')
  })

  it('sends a press made while a refused count is re-read', async () => {
    let reread: () => void = () => {}
    let answer: () => void = () => {}
    api.updateThing.mockRejectedValueOnce(readOnly(403))
    api.updateThing.mockImplementation(
      (_id: string, patch: { quantity: number }) =>
        new Promise((done) => {
          answer = () => {
            shown = thing({ quantity: patch.quantity })
            done(structuredClone(shown))
          }
        }),
    )
    await open({ quantity: 2 }, true)
    api.getThing.mockImplementation(
      () =>
        new Promise((done) => {
          reread = () => done(structuredClone(shown))
        }),
    )
    await press(byLabel('One more'))
    // The re-read is on its way: another press.
    await press(byLabel('One more'))
    reread()
    await flushPromises()
    // The refusal put the saved ×2 back, so the press made ×3: sent once the
    // re-read is in, and on the tile while it is on its way.
    expect(api.updateThing.mock.calls.map((call) => call[1])).toEqual([
      { quantity: 3 },
      { quantity: 3 },
    ])
    expect(value()).toBe('×3')
    answer()
    await flushPromises()
    expect(value()).toBe('×3')
  })

  it('leaves the Thing the page moved to during a re-read alone', async () => {
    const DESK = '019f0000-0000-7000-8000-0000000000e9'
    let rereadLamp: () => void = () => {}
    api.updateThing.mockRejectedValueOnce(readOnly(403))
    api.updateThing.mockImplementation(async (id: string, patch: { quantity: number }) =>
      structuredClone(thing({ id, quantity: patch.quantity })),
    )
    await open({ quantity: 2 }, true)
    const lamp = structuredClone(shown)
    api.getThing.mockImplementationOnce(
      () =>
        new Promise((done) => {
          rereadLamp = () => done(lamp)
        }),
    )
    await press(byLabel('One more'))
    // The re-read is on its way: another press, then the page goes to Desk.
    await press(byLabel('One more'))
    shown = thing({ id: DESK, name: 'Desk', quantity: 5 })
    await thingPageRouter().push(`/things/${DESK}`)
    await flushPromises()
    rereadLamp()
    await flushPromises()

    // Lamp's pressed count is not put on Desk's tile.
    expect(value()).toBe('×5')
  })

  it('shows the last saved count when the re-read after a refusal fails, and no "Saved"', async () => {
    let answerFirst: () => void = () => {}
    let refuse: () => void = () => {}
    api.updateThing.mockImplementationOnce(
      (_id: string, patch: { quantity: number }) =>
        new Promise((done) => {
          answerFirst = () => {
            shown = thing({ quantity: patch.quantity })
            done(structuredClone(shown))
          }
        }),
    )
    api.updateThing.mockImplementationOnce(
      () =>
        new Promise((_done, fail) => {
          refuse = () => fail(readOnly(403))
        }),
    )
    await open({ quantity: 2 }, true)
    // ×3 is on its way when ×4 is pressed; ×3 is saved and ×4 sent, ×5 is
    // pressed meanwhile, then ×4 is refused.
    await press(byLabel('One more'))
    await press(byLabel('One more'))
    answerFirst()
    await flushPromises()
    await press(byLabel('One more'))
    api.getThing.mockRejectedValueOnce(new Error('offline'))
    refuse()
    await flushPromises()

    // The last count the server answered, not one pressed after it.
    expect(value()).toBe('×3')
    expect(document.body.textContent).toContain('You can view this workspace but not edit it.')
    expect(document.body.textContent).not.toContain('Saved, but')
  })

  it('tells which Thing a refused count was for, and leaves the Thing on the page alone', async () => {
    const DESK = '019f0000-0000-7000-8000-0000000000e9'
    let refuse: () => void = () => {}
    api.updateThing.mockImplementation((id: string) =>
      id === LAMP
        ? new Promise((_done, fail) => {
            refuse = () => fail(readOnly(403))
          })
        : new Promise(() => {}),
    )
    await open({ quantity: 2 }, true)
    await press(byLabel('One more'))
    shown = thing({ id: DESK, name: 'Desk', quantity: 5 })
    await thingPageRouter().push(`/things/${DESK}`)
    await flushPromises()
    await press(byLabel('One more'))
    const reads = api.getThing.mock.calls.length
    refuse()
    await flushPromises()

    expect(document.body.textContent).toContain(
      'Lamp: You can view this workspace but not edit it.',
    )
    // Desk is not re-read: its own pressed ×6 stays.
    expect(api.getThing.mock.calls.length).toBe(reads)
    expect(value()).toBe('×6')
  })

  it('goes down to 0, out of stock, and no further', async () => {
    api.updateThing.mockImplementation(async (_id: string, patch: { quantity: number }) => {
      shown = thing({ quantity: patch.quantity })
      return structuredClone(shown)
    })
    await open({ quantity: 1 }, true)
    await press(byLabel('One fewer'))
    await flushPromises()

    expect(api.updateThing).toHaveBeenCalledWith(LAMP, { quantity: 0 })
    expect(value()).toBe('0 · out of stock')
    expect((byLabel('One fewer') as HTMLButtonElement).disabled).toBe(true)
  })

  it('puts the count back and says why when the save is refused', async () => {
    api.updateThing.mockRejectedValue(readOnly(403))
    await open({ quantity: 2 }, true)
    await press(byLabel('One fewer'))

    expect(value()).toBe('×2')
    expect(document.body.textContent).toContain('You can view this workspace but not edit it.')
  })

  it('has no steps out of edit mode', async () => {
    await open({ quantity: 2 })
    expect(byLabel('One more')).toBeNull()
  })
})

describe('the quantity of a counted thing (a consumable)', () => {
  const value = () =>
    [...document.body.querySelectorAll('.t-spec')]
      .find((node) => node.querySelector('.t-spec__label')?.textContent === 'Quantity')
      ?.querySelector('.t-spec__value')
      ?.textContent?.trim()

  it('steps in view mode too: taking one is one press, saved at once', async () => {
    api.updateThing.mockImplementation(async (_id: string, patch: { quantity: number }) => {
      shown = thing({ quantity: patch.quantity, counted: true })
      return structuredClone(shown)
    })
    await open({ quantity: 7, counted: true })
    await press(byLabel('One fewer'))
    await flushPromises()

    expect(api.updateThing).toHaveBeenCalledTimes(1)
    expect(api.updateThing).toHaveBeenCalledWith(LAMP, { quantity: 6 })
    expect(value()).toBe('×6')
  })

  it('has no steps for a viewer', async () => {
    asRole('viewer')
    await open({ quantity: 7, counted: true })
    expect(byLabel('One fewer')).toBeNull()
    expect(value()).toBe('×7')
  })
})

describe('the edit form refused for the role', () => {
  it('says so in plain words, brought into view and focused', async () => {
    const scrolled: Element[] = []
    vi.spyOn(HTMLElement.prototype, 'scrollIntoView').mockImplementation(function (
      this: HTMLElement,
    ) {
      scrolled.push(this)
    })
    api.updateThing.mockRejectedValue(readOnly(403))
    await open()
    await press(byLabel('Edit'))
    const save = [...document.body.querySelectorAll('dialog[open] button')].find(
      (node) => node.textContent?.trim() === 'Save',
    )
    await press(save)

    const notice = document.body.querySelector<HTMLElement>('dialog[open] .ik-notice--error')
    expect(notice?.textContent?.trim()).toBe('You can view this workspace but not edit it.')
    expect(scrolled).toContain(notice)
    expect(document.activeElement).toBe(notice)
  })
})
