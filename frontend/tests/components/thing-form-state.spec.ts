// The Thing form's state (useThingFormState) without the modal: where a new
// Thing goes, what reopening the form starts from, Save's busy and failure
// states, and the workspace's currency arriving late without overriding a
// currency the user picked or the caller passed.
import { ApiError } from '@inator/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, reactive, ref } from 'vue'

const PLACE = '019f0000-0000-7000-8000-0000000000e1'
const created = { id: '019f0000-0000-7000-8000-0000000000e2', name: 'Cable' }
const never = () => new Promise<never>(() => {})

const api = vi.hoisted(() => ({
  settings: vi.fn(),
  tags: vi.fn(),
  placeTree: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(),
  nextAssetId: vi.fn(),
  createThing: vi.fn(),
  updateThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import type { Thing } from '../../src/api/contracts'
import { useThingFormState, type ThingFormSource } from '../../src/lib/thingFormState'

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  setActivePinia(createPinia())
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.tags.mockResolvedValue([{ name: 'tools' }])
  api.placeTree.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.nextAssetId.mockResolvedValue({ asset_label: '000-009' })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  vi.clearAllMocks()
})

function form(source: Partial<ThingFormSource> = {}) {
  const show = ref(false)
  const saved = vi.fn()
  let state!: ReturnType<typeof useThingFormState>
  const props = reactive<ThingFormSource>({ thing: null, parent: null, initial: {}, ...source })
  wrapper = mount(
    defineComponent({
      setup() {
        state = useThingFormState(props, show, saved)
        return () => null
      },
    }),
  )
  const open = async () => {
    show.value = true
    await flushPromises()
  }
  const close = async () => {
    show.value = false
    await flushPromises()
  }
  return { state, open, close, saved }
}

describe('a new Thing', () => {
  it('opens again in no place, not the place picked last time', async () => {
    const { state, open, close } = form()
    await open()
    state.parentId.value = PLACE
    state.parentPath.value = [{ id: PLACE, name: 'Garage', is_place: true }]
    await close()
    await open()
    expect(state.parentId.value).toBeNull()
    expect(state.parentPath.value).toEqual([])
  })

  it('added inside a Thing is created in it', async () => {
    const { state, open, saved } = form({ parent: { id: PLACE, name: 'Garage', is_place: true } })
    await open()
    state.draft.value.name = 'Cable'
    api.createThing.mockResolvedValueOnce(created)
    await state.save()
    expect(api.createThing.mock.calls[0]![0]).toMatchObject({ name: 'Cable', parent_id: PLACE })
    expect(saved).toHaveBeenCalledWith(created)
  })

  it('offers the workspace tags and, as a placeholder, the next free number', async () => {
    const { state, open, close } = form()
    await open()
    expect(state.tagOptions.value).toEqual([{ label: 'tools', value: 'tools' }])
    expect(state.nextAsset.value).toBe('000-009')
    // Opened again, the number is asked for again, not the last one shown.
    await close()
    api.nextAssetId.mockImplementation(never)
    await open()
    expect(state.nextAsset.value).toBe('')
  })
})

describe('Save', () => {
  it('is busy while it runs and clears the last failure as it starts', async () => {
    const { state, open } = form()
    await open()
    state.draft.value.name = 'Cable'
    api.createThing.mockRejectedValueOnce(new Error())
    await state.save()
    expect(state.failure.value).not.toBe('')
    let answer!: (value: unknown) => void
    api.createThing.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
    const saving = state.save()
    expect(state.saving.value).toBe(true)
    expect(state.failure.value).toBe('')
    answer(created)
    await saving
    expect(state.saving.value).toBe(false)
  })

  it("shows a failure and the form's problems until the form opens again", async () => {
    const { state, open, close } = form()
    await open()
    state.draft.value.quantity = -1
    await state.save()
    expect(state.errors.value.quantity).toBeTruthy()
    state.draft.value.quantity = 1
    api.createThing.mockRejectedValueOnce(new Error())
    await state.save()
    expect(state.failure.value).not.toBe('')
    await close()
    await open()
    expect(state.failure.value).toBe('')
    expect(state.errors.value).toEqual({})
  })
})

describe("the workspace's currency, read late", () => {
  it('does not replace a currency the user picked', async () => {
    let settings!: (value: unknown) => void
    api.settings.mockImplementationOnce(() => new Promise((resolve) => (settings = resolve)))
    const { state, open } = form()
    await open()
    state.pickCurrency('GBP')
    // A cleared picker is no pick.
    state.pickCurrency(null)
    settings({ default_currency: 'PLN' })
    await flushPromises()
    expect(state.draft.value.currency).toBe('GBP')
  })

  it('applies again once the form is opened again', async () => {
    const { state, open, close } = form()
    await open()
    state.pickCurrency('GBP')
    await close()
    // Another workspace, whose currency arrives after the form opens.
    workspaceStore.sync({
      workspaces: [{ id: 'w2', name: 'Shop', kind: 'shared', role: 'owner' }],
      default_workspace_id: 'w2',
    })
    let settings!: (value: unknown) => void
    api.settings.mockImplementationOnce(() => new Promise((resolve) => (settings = resolve)))
    await open()
    settings({ default_currency: 'PLN' })
    await flushPromises()
    expect(state.draft.value.currency).toBe('PLN')
  })

  it('does not replace the currency the caller started the Thing with', async () => {
    let settings!: (value: unknown) => void
    api.settings.mockImplementationOnce(() => new Promise((resolve) => (settings = resolve)))
    const { state, open } = form({ initial: { currency: 'CHF' } })
    await open()
    settings({ default_currency: 'PLN' })
    await flushPromises()
    expect(state.draft.value.currency).toBe('CHF')
  })
})

describe('what counts as an unsaved change', () => {
  it('a form as it opened has none', async () => {
    const { state, open } = form()
    await open()
    expect(state.dirty.value).toBe(false)
  })

  it('the name', async () => {
    const { state, open } = form()
    await open()
    state.draft.value.name = 'Cable'
    expect(state.dirty.value).toBe(true)
    state.draft.value.name = ''
    expect(state.dirty.value).toBe(false)
  })

  it('the place', async () => {
    const { state, open } = form()
    await open()
    state.parentId.value = PLACE
    expect(state.dirty.value).toBe(true)
    state.parentId.value = null
    expect(state.dirty.value).toBe(false)
  })

  it('the classes', async () => {
    const { state, open } = form()
    await open()
    state.classIds.value = ['019f0000-0000-7000-8000-0000000000c1']
    expect(state.dirty.value).toBe(true)
    state.classIds.value = []
    expect(state.dirty.value).toBe(false)
  })

  it('a custom value, unless it was typed and emptied again', async () => {
    const { state, open } = form()
    await open()
    state.fieldValues.value = { field: 'Blue' }
    expect(state.dirty.value).toBe(true)
    state.fieldValues.value = { field: '  ' }
    expect(state.dirty.value).toBe(false)
  })

  it('a block taken off', async () => {
    const { state, open } = form()
    await open()
    state.removed.value = { details: true, purchase: false }
    expect(state.dirty.value).toBe(true)
  })

  it('counts nothing while the form is closed', async () => {
    const { state, open, close } = form()
    await open()
    state.draft.value.name = 'Cable'
    expect(state.dirty.value).toBe(true)
    await close()
    expect(state.dirty.value).toBe(false)
  })
})

describe('a currency the server refuses', () => {
  // Priced in a code saved before only ISO 4217 codes were taken.
  const radio = {
    id: '019f0000-0000-7000-8000-0000000000e3',
    parent_id: null,
    name: 'Radio',
    is_place: false,
    status: 'owned',
    quantity: 1,
    price: '40.00',
    currency: 'ZZZ',
    tags: [],
    path: [],
    classes: [],
    applied_classes: [],
    details_shown: true,
    hidden_fields: [],
    builtin_fields: { details: [], purchase: [] },
    purchase_shown: true,
  } as unknown as Thing
  const refused = (field: string) =>
    new ApiError(
      new Response(null, { status: 422 }),
      'Unprocessable',
      { detail: [{ loc: ['body', field], msg: 'Value error', type: 'value_error' }] },
      'PATCH',
    )

  it('is said on the Currency field until another one is picked', async () => {
    const { state, open } = form({ thing: radio })
    await open()
    state.draft.value.price = '35'
    api.updateThing.mockRejectedValueOnce(refused('currency'))
    await state.save()
    expect(api.updateThing.mock.calls[0]![1]).toMatchObject({ price: '35', currency: 'ZZZ' })
    expect(state.errors.value.currency).toBe('Pick a currency from the list')
    state.pickCurrency('UAH')
    await flushPromises()
    expect(state.errors.value.currency).toBeUndefined()
  })

  it('is not what another refused field is said on', async () => {
    const { state, open } = form({ thing: radio })
    await open()
    state.draft.value.price = '35'
    api.updateThing.mockRejectedValueOnce(refused('price'))
    await state.save()
    expect(state.failure.value).not.toBe('')
    expect(state.errors.value.currency).toBeUndefined()
  })
})
