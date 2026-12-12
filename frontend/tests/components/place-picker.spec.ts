// Where a Thing goes, chosen the same way in the Move modal and the Add form:
// the Things picked lately, the tree of the Things that hold Things, or a
// search over every Thing with its whole path (the ones picked lately first,
// then those that hold Things); never the Thing itself nor anything inside it.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { Modal } from '@inator3000/ui-kit/v2'
import type { ThingRef } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  placeTree: vi.fn(),
  listThings: vi.fn(),
  moveThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import MoveModal from '../../src/components/MoveModal.vue'
import PlaceField from '../../src/components/PlaceField.vue'
import PlacePicker from '../../src/components/PlacePicker.vue'
import { canHold, placeRows, rankedFound } from '../../src/lib/placePicker'

const GARAGE = 'garage'
const RACK = 'rack'
const SHELF = 'shelf'
const ROOM = 'room'
const TREE = [
  { id: GARAGE, parent_id: null, name: 'Гараж' },
  { id: ROOM, parent_id: null, name: 'Кімната' },
  { id: RACK, parent_id: GARAGE, name: 'Стійка' },
  { id: SHELF, parent_id: RACK, name: 'Полиця з дуже довгою назвою для старих кабелів' },
]
const ref_ = (id: string, name: string): ThingRef => ({ id, name })
const found = (id: string, name: string, path: ThingRef[], children_count = 0) => ({
  id,
  name,
  children_count,
  path,
})
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

describe('the place tree', () => {
  it('puts each place under its parent, with its depth and path', () => {
    expect(
      placeRows(TREE).map((row) => [row.name, row.depth, row.path.map((p) => p.name)]),
    ).toEqual([
      ['Гараж', 0, []],
      ['Стійка', 1, ['Гараж']],
      ['Полиця з дуже довгою назвою для старих кабелів', 2, ['Гараж', 'Стійка']],
      ['Кімната', 0, []],
    ])
  })

  it('leaves out a blocked place with everything under it', () => {
    expect(placeRows(TREE, new Set([RACK])).map((row) => row.id)).toEqual([GARAGE, ROOM])
  })

  it('puts a place whose parent it does not know at the top', () => {
    const rows = placeRows([{ id: 'box', parent_id: 'gone-place', name: 'Box' }])
    expect(rows).toEqual([{ id: 'box', name: 'Box', depth: 0, path: [], cover: null }])
  })

  it("carries a place's cover to its row, for the photo at its start", () => {
    const cover = {
      id: 'p',
      thumbnail_url: '/api/things/box/photos/p/thumbnail',
      width: 4,
      height: 3,
    }
    const [row] = placeRows([{ id: 'box', parent_id: null, name: 'Box', cover }])
    expect(row.cover).toEqual(cover)
  })
})

describe('what a found Thing may hold', () => {
  const server = found('server', 'Сервер', [ref_(GARAGE, 'Гараж'), ref_(RACK, 'Стійка')])
  it('anything, when nothing is moving', () => {
    expect(canHold(server, null)).toBe(true)
  })
  it('not the moving Thing itself, nor anything inside it', () => {
    expect(canHold(server, 'server')).toBe(false)
    expect(canHold(server, RACK)).toBe(false)
    expect(canHold(server, ROOM)).toBe(true)
  })
})

describe('what a search found, in the order offered', () => {
  const lamp = found('lamp', 'Лампа', [])
  const shelf = found(SHELF, 'Полиця', [], 3)
  const room = found(ROOM, 'Кімната', [], 0)
  it('the ones picked lately first, then those holding Things, else as found', () => {
    expect(rankedFound([lamp, shelf, room], []).map((one) => one.id)).toEqual([SHELF, 'lamp', ROOM])
    expect(rankedFound([lamp, shelf, room], [ROOM, 'lamp']).map((one) => one.id)).toEqual([
      ROOM,
      'lamp',
      SHELF,
    ])
  })
})

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  api.placeTree.mockReset().mockResolvedValue({ items: TREE })
  api.listThings.mockReset().mockResolvedValue(empty)
  api.moveThing.mockReset()
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

function mountIn(render: () => ReturnType<typeof h>) {
  wrapper = mount(() => render(), {
    attachTo: document.body,
    global: { stubs: { transition: false } },
  })
}
const rows = () => [...document.body.querySelectorAll('.ik-row')]
const names = () => rows().map((row) => row.querySelector('.t-strong')?.textContent)
const rowNamed = (text: string) => rows().find((row) => row.textContent?.includes(text))
// The row's button: a disabled one (where it is now) takes no click.
const choose = (text: string) => press(rowNamed(text)?.querySelector('button'))
async function type(text: string) {
  const input = document.body.querySelector('input')
  if (!input) throw new Error('no search')
  input.value = text
  input.dispatchEvent(new Event('input'))
  // The search waits for typing to pause.
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
async function press(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such row')
  element.click()
  await flushPromises()
}

describe('the picker', () => {
  it('offers the top level and the tree, indented, and says where it is now', async () => {
    const picks: unknown[][] = []
    mountIn(() =>
      h(PlacePicker, {
        open: true,
        current: RACK,
        onPick: (...args: unknown[]) => picks.push(args),
      }),
    )
    await flushPromises()

    expect(names()).toEqual([
      'Top level',
      'Гараж',
      'Стійка',
      'Полиця з дуже довгою назвою для старих кабелів',
      'Кімната',
    ])
    const indents = rows().map((row) =>
      (row as HTMLElement).style.getPropertyValue('--ik-row-indent'),
    )
    expect(indents).toEqual(['0px', '0px', '22px', '44px', '0px'])
    expect(rowNamed('Стійка')?.textContent).toContain('here now')
    // Where it is already is no choice.
    await choose('Стійка')
    await choose('Кімната')
    await choose('Top level')
    expect(picks).toEqual([
      [ROOM, [ref_(ROOM, 'Кімната')]],
      [null, []],
    ])
  })

  it('searches every Thing as typing pauses, and shows where each lives', async () => {
    const picks: unknown[][] = []
    mountIn(() =>
      h(PlacePicker, {
        open: true,
        current: null,
        onPick: (...args: unknown[]) => picks.push(args),
      }),
    )
    await flushPromises()
    api.listThings.mockResolvedValue({
      ...empty,
      items: [found('server', 'Сервер eva-02', [ref_(GARAGE, 'Гараж'), ref_(RACK, 'Стійка')])],
    })

    await type('сервер')

    expect(api.listThings).toHaveBeenLastCalledWith({ q: '"сервер"', limit: 50 })
    expect(rowNamed('Сервер eva-02')?.querySelector('.t-path')?.getAttribute('title')).toBe(
      'Гараж › Стійка',
    )
    expect(rowNamed('Кімната')).toBeUndefined()
    await choose('Сервер eva-02')
    expect(picks).toEqual([
      [
        'server',
        [ref_(GARAGE, 'Гараж'), ref_(RACK, 'Стійка'), { id: 'server', name: 'Сервер eva-02' }],
      ],
    ])
  })

  it('offers what was picked last first the next time, an empty Thing found too', async () => {
    const picks: unknown[][] = []
    const props = ref({ open: true, current: null as string | null })
    mountIn(() =>
      h(PlacePicker, { ...props.value, onPick: (...args: unknown[]) => picks.push(args) }),
    )
    await flushPromises()
    // An empty room holds nothing, so it is in no tree: a search finds it.
    api.listThings.mockResolvedValue({
      ...empty,
      items: [found('lamp', 'Лампа', []), found('empty', 'Порожня кімната', [])],
    })
    await type('кімн')
    await choose('Порожня кімната')
    expect(picks.at(-1)).toEqual(['empty', [{ id: 'empty', name: 'Порожня кімната' }]])

    // Opened again: the tree (the empty room holds nothing, so it is not in it).
    props.value = { open: false, current: null }
    await flushPromises()
    props.value = { open: true, current: null }
    await flushPromises()
    expect(rowNamed('Порожня кімната')).toBeUndefined()
    await choose('Кімната')
    props.value = { open: false, current: null }
    await flushPromises()
    props.value = { open: true, current: null }
    await flushPromises()
    expect(names().slice(0, 2)).toEqual(['Top level', 'Кімната'])
    expect(rowNamed('Кімната')?.textContent).toContain('recent')
  })

  it('looks for a name with a colon, quote or bracket as typed, not as a query', async () => {
    mountIn(() => h(PlacePicker, { open: true, current: null, onPick: () => {} }))
    await flushPromises()
    // The server reads `q` in the search language (docs/reference/query-language.md): only
    // one quoted phrase, \" and \\ escaped, is the name itself.
    const name = '19" rack: top (A)\\'
    api.listThings.mockImplementation(async ({ q }: { q?: string }) =>
      q === '"19\\" rack: top (A)\\\\"'
        ? { ...empty, items: [found(RACK, name, [ref_(GARAGE, 'Гараж')], 1)] }
        : Promise.reject(new Error(`not a phrase: ${q}`)),
    )

    await type(name)

    expect(rowNamed(name)).toBeDefined()
    expect(document.body.textContent).not.toContain('could not be loaded')
  })

  it('never offers the moving Thing nor what it holds, in the tree or found', async () => {
    // A box in the garage holds a drawer that holds Things: both are in the tree.
    api.placeTree.mockResolvedValue({
      items: [
        ...TREE,
        { id: 'box', parent_id: GARAGE, name: 'Коробка' },
        { id: 'drawer', parent_id: 'box', name: 'Шухляда' },
      ],
    })
    api.listThings.mockImplementation(async (query: { within?: string; q?: string }) =>
      query.within === 'box'
        ? { ...empty, items: [found('drawer', 'Шухляда', [ref_('box', 'Коробка')], 1)] }
        : {
            ...empty,
            items: [
              found('box', 'Коробка', [ref_(GARAGE, 'Гараж')]),
              found('cable', 'Кабель', [ref_(GARAGE, 'Гараж'), ref_('box', 'Коробка')]),
              found('lamp', 'Лампа', [ref_(ROOM, 'Кімната')]),
            ],
          },
    )
    mountIn(() => h(PlacePicker, { open: true, current: GARAGE, moving: 'box' }))
    await flushPromises()

    expect(api.listThings).toHaveBeenCalledWith({ within: 'box', q: 'has:children', limit: 200 })
    expect(rowNamed('Коробка')).toBeUndefined()
    expect(rowNamed('Шухляда')).toBeUndefined()
    expect(rowNamed('Стійка')).toBeDefined()

    await type('а')
    expect(names()).toEqual(['Top level', 'Лампа'])
  })

  it('leaves out a moving Thing with the Things under it', async () => {
    mountIn(() => h(PlacePicker, { open: true, current: GARAGE, moving: RACK }))
    await flushPromises()
    expect(names()).toEqual(['Top level', 'Гараж', 'Кімната'])
  })

  it('asks once typing pauses, for what was typed last', async () => {
    mountIn(() => h(PlacePicker, { open: true, current: null }))
    await flushPromises()
    const input = document.body.querySelector('input') as HTMLInputElement
    for (const text of ['с', 'се', 'сер']) {
      input.value = text
      input.dispatchEvent(new Event('input'))
      await flushPromises()
    }
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    const searches = api.listThings.mock.calls.filter(([query]) => 'q' in query)
    expect(searches).toEqual([[{ q: '"сер"', limit: 50 }]])
  })

  it('says when nothing matches', async () => {
    mountIn(() => h(PlacePicker, { open: true, current: null }))
    await flushPromises()
    await type('zzz')
    expect(document.body.textContent).toContain('Nothing else matches.')
  })

  it('offers no choice of where it is now, at the top level or found', async () => {
    const picks: unknown[][] = []
    const current = ref<string | null>(null)
    mountIn(() =>
      h(PlacePicker, {
        open: true,
        current: current.value,
        onPick: (...args: unknown[]) => picks.push(args),
      }),
    )
    await flushPromises()
    expect(rowNamed('Top level')?.textContent).toContain('here now')
    await choose('Top level')
    expect(picks).toEqual([])

    current.value = 'server'
    api.listThings.mockResolvedValue({
      ...empty,
      items: [found('server', 'Сервер eva-02', [ref_(RACK, 'Стійка')])],
    })
    await type('сервер')
    expect(rowNamed('Сервер eva-02')?.textContent).toContain('here now')
    await choose('Сервер eva-02')
    expect(picks).toEqual([])
  })

  it('searches for what is typed, without the spaces around it', async () => {
    mountIn(() => h(PlacePicker, { open: true, current: null }))
    await flushPromises()
    await type('  кабел ')
    expect(api.listThings).toHaveBeenLastCalledWith({ q: '"кабел"', limit: 50 })
  })

  it('shows what was typed last, even when an earlier answer comes later', async () => {
    let slow!: (value: unknown) => void
    api.listThings.mockImplementation((query: { q?: string }) =>
      query.q === '"ла"'
        ? new Promise((resolve) => (slow = resolve))
        : Promise.resolve({ ...empty, items: [found('lamp', 'Лампа', [])] }),
    )
    mountIn(() => h(PlacePicker, { open: true, current: null }))
    await flushPromises()
    await type('ла')
    await type('лам')

    slow({ ...empty, items: [found('drill', 'Лазерний рівень', [])] })
    await flushPromises()

    expect(names()).toEqual(['Top level', 'Лампа'])
  })

  it('opens again on the tree, not on the last search', async () => {
    const open = ref(true)
    mountIn(() => h(PlacePicker, { open: open.value, current: null }))
    await flushPromises()
    await type('zzz')
    open.value = false
    await flushPromises()
    open.value = true
    await flushPromises()

    expect(document.body.querySelector('input')?.value).toBe('')
    expect(names()).toContain('Гараж')
    // Once: the emptied search asks nothing more.
    api.placeTree.mockClear()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(api.placeTree).not.toHaveBeenCalled()
  })

  it('tries a failed search again when it is typed again', async () => {
    mountIn(() => h(PlacePicker, { open: true, current: null }))
    await flushPromises()
    api.listThings.mockRejectedValueOnce(new Error('offline'))
    await type('лампа')
    await type('лампа ')
    expect(api.listThings.mock.calls.filter(([query]) => 'q' in query)).toHaveLength(2)
  })
})

describe('Move', () => {
  const thing = { id: 'box', name: 'Коробка', parent_id: GARAGE } as never

  it('moves the Thing where it is picked and closes', async () => {
    const show = ref(true)
    const moved: unknown[] = []
    api.moveThing.mockResolvedValue({ id: 'box', parent_id: ROOM })
    mountIn(() =>
      h(MoveModal, {
        thing,
        show: show.value,
        'onUpdate:show': (value: boolean) => {
          show.value = value
        },
        onMoved: (value: unknown) => moved.push(value),
      }),
    )
    await flushPromises()

    await choose('Кімната')

    expect(api.moveThing).toHaveBeenCalledWith('box', ROOM)
    expect(moved).toEqual([{ id: 'box', parent_id: ROOM }])
    expect(show.value).toBe(false)
  })

  it('says why a move was refused and stays open', async () => {
    const show = ref(true)
    api.moveThing.mockRejectedValue(new Error('That would put it inside itself'))
    mountIn(() =>
      h(MoveModal, {
        thing,
        show: show.value,
        'onUpdate:show': (value: boolean) => {
          show.value = value
        },
      }),
    )
    await flushPromises()

    await choose('Кімната')

    expect(document.body.textContent).toContain('That would put it inside itself')
    expect(show.value).toBe(true)
  })

  it('does not close while the move is on its way; closes once it lands', async () => {
    const show = ref(true)
    let land: (value: unknown) => void = () => {}
    api.moveThing.mockReturnValue(new Promise((resolve) => (land = resolve)))
    mountIn(() =>
      h(MoveModal, {
        thing,
        show: show.value,
        'onUpdate:show': (value: boolean) => {
          show.value = value
        },
      }),
    )
    await flushPromises()

    await choose('Кімната')
    // Escape on a native dialog: the browser fires `cancel` on it. Busy, it stays.
    document.body
      .querySelector('dialog.ik-modal[open]')
      ?.dispatchEvent(new Event('cancel', { cancelable: true }))
    await flushPromises()
    expect(show.value).toBe(true)

    land({ id: 'box', parent_id: ROOM })
    await flushPromises()
    expect(show.value).toBe(false)
  })
})

describe("the Add form's Where it lives", () => {
  it('shows the place picked, by its whole path', async () => {
    const Host = defineComponent({
      setup() {
        const parentId = ref<string | null>(null)
        const path = ref<ThingRef[]>([])
        return () =>
          h('div', [
            h(PlaceField, {
              modelValue: parentId.value,
              'onUpdate:modelValue': (value: string | null) => {
                parentId.value = value
              },
              path: path.value,
              'onUpdate:path': (value: ThingRef[]) => {
                path.value = value
              },
            }),
            h('output', { id: 'chosen' }, String(parentId.value)),
          ])
      },
    })
    mountIn(() => h(Host))
    expect(document.body.textContent).toContain('Not in a place')

    await press(document.body.querySelector('[aria-label="Choose where it lives"]'))
    await choose('Полиця з дуже довгою')

    expect(document.body.querySelector('#chosen')?.textContent).toBe(SHELF)
    const field = document.body.querySelector('.t-place-field')
    expect(field?.querySelector('.t-path')?.getAttribute('title')).toBe(
      'Гараж › Стійка › Полиця з дуже довгою назвою для старих кабелів',
    )
    expect(field?.textContent).toContain('Change')
    // The choice made, the picker closes.
    expect(wrapper?.findComponent(Modal).props('show')).toBe(false)
  })
})

// Some of a Thing of several can go: the Move dialog asks how many, all of
// them unless changed. Fewer than all splits it on the server; all is the
// plain move. A Thing of one is asked nothing.
describe('Move, how many', () => {
  function openMove(quantity: number, parent_id: string | null = GARAGE) {
    const show = ref(true)
    const moved: unknown[] = []
    const thing = { id: 'cells', name: 'Батарейки', parent_id, quantity } as never
    mountIn(() =>
      h(MoveModal, {
        thing,
        show: show.value,
        'onUpdate:show': (value: boolean) => {
          show.value = value
        },
        onMoved: (value: unknown) => moved.push(value),
      }),
    )
    return { show, moved }
  }
  const howMany = () =>
    document.body.querySelector<HTMLInputElement>('[data-testid="move-how-many"] input')
  async function count(value: string) {
    const input = howMany()
    if (!input) throw new Error('no How many')
    input.value = value
    input.dispatchEvent(new Event('input'))
    input.dispatchEvent(new Event('change'))
    await flushPromises()
  }

  it('asks nothing of a Thing of one', async () => {
    api.moveThing.mockResolvedValue({ id: 'cells', parent_id: ROOM })
    openMove(1)
    await flushPromises()
    expect(document.body.textContent).not.toContain('How many')
    expect(howMany()).toBeNull()

    await choose('Кімната')

    expect(api.moveThing).toHaveBeenCalledWith('cells', ROOM)
  })

  it('asks how many of several, all of them to start with, and moves them all as before', async () => {
    api.moveThing.mockResolvedValue({ id: 'cells', parent_id: ROOM, quantity: 5 })
    const { show } = openMove(5)
    await flushPromises()
    expect(document.body.textContent).toContain('How many')
    expect(howMany()?.value).toBe('5')
    expect(document.body.textContent).toContain('of 5')

    await choose('Кімната')

    expect(api.moveThing).toHaveBeenCalledWith('cells', ROOM)
    expect(show.value).toBe(false)
  })

  it('moves only that many when fewer are asked for, and hands on the Thing they went into', async () => {
    const split = { id: 'cells-2', parent_id: ROOM, quantity: 2 }
    api.moveThing.mockResolvedValue(split)
    const { show, moved } = openMove(5)
    await flushPromises()

    await count('2')
    expect(document.body.textContent).toContain('3 stay')
    await choose('Кімната')

    expect(api.moveThing).toHaveBeenCalledWith('cells', ROOM, null, 2)
    expect(moved).toEqual([split])
    expect(show.value).toBe(false)
  })

  it('keeps the count within 1 and how many there are', async () => {
    api.moveThing.mockResolvedValue({ id: 'cells-2', parent_id: ROOM })
    openMove(5)
    await flushPromises()

    await count('0')
    await choose('Кімната')
    expect(api.moveThing).toHaveBeenLastCalledWith('cells', ROOM, null, 1)
  })

  // Fewer than all of them, where it is now is a choice too: the split
  // lands right there, a Thing of its own beside the rest.
  it('splits that many off where it is now, the row saying so', async () => {
    const split = { id: 'cells-2', parent_id: GARAGE, quantity: 2 }
    api.moveThing.mockResolvedValue(split)
    const { show, moved } = openMove(5)
    await flushPromises()
    expect(rowNamed('Гараж')?.textContent).toContain('here now')

    await count('2')
    expect(rowNamed('Гараж')?.textContent).toContain('Split 2 here')
    expect(rowNamed('Кімната')?.textContent).not.toContain('Split')
    await choose('Гараж')

    expect(api.moveThing).toHaveBeenCalledWith('cells', GARAGE, null, 2)
    expect(moved).toEqual([split])
    expect(show.value).toBe(false)
  })

  it('offers no choice of where it is now while all of them would go', async () => {
    openMove(5)
    await flushPromises()
    await count('3')
    await count('5')
    expect(rowNamed('Гараж')?.textContent).not.toContain('Split')
    await choose('Гараж')
    expect(api.moveThing).not.toHaveBeenCalled()
  })

  it('splits at the top level too, when that is where it is', async () => {
    api.moveThing.mockResolvedValue({ id: 'cells-2', parent_id: null, quantity: 1 })
    openMove(3, null)
    await flushPromises()
    await count('1')
    expect(rowNamed('Top level')?.textContent).toContain('Split 1 here')
    await choose('Top level')
    expect(api.moveThing).toHaveBeenCalledWith('cells', null, null, 1)
  })

  it('starts at all of them again when opened again', async () => {
    const { show } = openMove(5)
    await flushPromises()
    await count('2')
    show.value = false
    await flushPromises()
    show.value = true
    await flushPromises()
    expect(howMany()?.value).toBe('5')
  })
})
