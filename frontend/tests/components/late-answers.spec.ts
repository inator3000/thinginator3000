// Late answers after the user moved on (audit C4, C5, C8): a slot's Fill
// dialog takes the class of the slot it is open for; a search typed just
// before leaving the Things list does not follow to the next page; the class
// editor shows the class in the address, not one that answered late.
import { flushPromises, mount } from '@vue/test-utils'
import { clearToasts, ConfirmHost, Toaster } from '@inator/ui-kit/v2'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { answerLeave, stopAnswering } from './leave-question'

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the built-in classes' custom fields.
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  lists: vi.fn(async () => ({ items: [] })),
  getClass: vi.fn(),
  classes: vi.fn(),
  createClass: vi.fn(),
  updateClass: vi.fn(),
  deleteClass: vi.fn(),
  slotCandidates: vi.fn(),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  imports: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import FillSlotModal from '../../src/components/FillSlotModal.vue'
import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import ThingsView from '../../src/views/things/ThingsView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

const CPU = '019f0000-0000-7000-8000-0000000000c1'
const PSU = '019f0000-0000-7000-8000-0000000000c2'

function cls(id: string, name: string, fields: { name: string; type: string }[] = []) {
  return {
    id,
    name,
    description: null,
    fields: fields.map((field, index) => ({
      id: `${id.slice(0, -2)}f${index}`,
      unit: null,
      required: false,
      min: 0,
      max: null,
      accepts_classes: [],
      values_count: 0,
      slotted_count: 0,
      ...field,
    })),
    things_count: 0,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
  }
}

function slotField(id: string, name: string, accepts: { id: string; name: string } | null) {
  return {
    id,
    name,
    type: 'item',
    unit: null,
    required: false,
    value: null,
    slot: { min: 0, max: 1, count: 0, accepts_classes: accepts ? [accepts] : [], things: [] },
  }
}

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  stopAnswering()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
})

function deferred<T>() {
  let resolve: (value: T) => void = () => {}
  let reject: (error: unknown) => void = () => {}
  const promise = new Promise<T>((done, fail) => {
    resolve = done
    reject = fail
  })
  return { promise, resolve, reject }
}

function buttonNamed(name: string) {
  return [...document.body.querySelectorAll('button')].find(
    (button) => button.textContent?.trim() === name,
  )
}

/** What the open dialogs say: the kit's v2 Modal keeps a closed one in the DOM. */
function openDialogText() {
  return [...document.body.querySelectorAll('dialog.ik-modal[open]')]
    .map((dialog) => dialog.textContent)
    .join('\n')
}

function mountWithRouter(router: ReturnType<typeof createRouter>) {
  // As the app's frame mounts a page: AppScaffold's Toaster and ConfirmHost, no naive provider.
  wrapper = mount(
    {
      components: { ConfirmHost, Toaster },
      template: '<router-view /><Toaster /><ConfirmHost />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
}

describe('the Fill dialog', () => {
  it('takes the class of the slot it is open for, not of the one opened before', async () => {
    const cpuClass = deferred<ReturnType<typeof cls>>()
    api.getClass.mockReturnValue(cpuClass.promise)
    api.slotCandidates.mockResolvedValue({
      accepts_classes: [],
      inside: [],
      accepted: [],
      others: [],
    })
    const show = ref(false)
    const field = ref(
      slotField('019f0000-0000-7000-8000-0000000000e1', 'CPU', { id: CPU, name: 'Processor' }),
    )
    const host = defineComponent({
      setup: () => () =>
        h(FillSlotModal, {
          show: show.value,
          'onUpdate:show': (value: boolean) => (show.value = value),
          thing: { id: 'eva', name: 'eva-02' },
          field: field.value,
          className: 'Server',
        }),
    })
    wrapper = mount(host, { attachTo: document.body })
    show.value = true
    await flushPromises()
    show.value = false
    await nextTick()
    field.value = slotField('019f0000-0000-7000-8000-0000000000e2', 'PSU', null)
    show.value = true
    await flushPromises()

    cpuClass.resolve(cls(CPU, 'Processor', [{ name: 'Cores', type: 'number' }]))
    await flushPromises()
    const picker = wrapper.findComponent({ name: 'SegmentedPicker' })
    picker.vm.$emit('update:modelValue', 'new')
    await flushPromises()

    expect(document.body.textContent).not.toContain('Cores')
  })
})

describe('the Things search', () => {
  it('typed just before opening a Thing stays on the list', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    api.listThings.mockResolvedValue(empty)
    api.placeTree.mockResolvedValue({ items: [] })
    api.tags.mockResolvedValue([])
    api.imports.mockResolvedValue({ items: [] })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/things', component: ThingsView },
        { path: '/:rest(.*)*', component: { template: '<p>thing page</p>' } },
      ],
    })
    await router.push('/things')
    mountWithRouter(router)
    await flushPromises()

    const search = wrapper!.find('input[type="search"], input')
    await search.setValue('drill')
    await router.push('/things/019f0000-0000-7000-8000-0000000000a2')
    await flushPromises()
    vi.advanceTimersByTime(1000)
    await flushPromises()

    expect(router.currentRoute.value.fullPath).toBe('/things/019f0000-0000-7000-8000-0000000000a2')
  })
})

describe('the class editor', () => {
  it('shows the class in the address when the previous one answers late', async () => {
    const first = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation((id: string) =>
      id === CPU ? first.promise : Promise.resolve(cls(PSU, 'Power supply')),
    )
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/classes/:id', component: ClassEditorView },
        { path: '/:rest(.*)*', component: { template: '<p />' } },
      ],
    })
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()

    first.resolve(cls(CPU, 'Processor'))
    await flushPromises()

    const names = [...document.body.querySelectorAll('input')].map((input) => input.value)
    expect(names).toContain('Power supply')
    expect(names).not.toContain('Processor')
  })
})

describe('the class editor going back', () => {
  it('keeps the class it returns to when the one it left answers late', async () => {
    const second = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation((id: string) =>
      id === CPU ? Promise.resolve(cls(CPU, 'Processor')) : second.promise,
    )
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/classes/:id', component: ClassEditorView },
        { path: '/:rest(.*)*', component: { template: '<p />' } },
      ],
    })
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    router.back()
    await flushPromises()
    await new Promise((done) => setTimeout(done, 20))
    await flushPromises()
    expect(router.currentRoute.value.params.id).toBe(CPU)

    second.resolve(cls(PSU, 'Power supply'))
    await flushPromises()

    const names = [...document.body.querySelectorAll('input')].map((input) => input.value)
    expect(names).toContain('Processor')
    expect(names).not.toContain('Power supply')
  })
})

describe('the class editor with unsaved changes', () => {
  it('asks before another class replaces them', async () => {
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/classes/:id', component: ClassEditorView },
        { path: '/:rest(.*)*', component: { template: '<p />' } },
      ],
    })
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = wrapper!.findAll('input').find((input) => input.element.value === 'Processor')
    await name!.setValue('Processor (renamed)')
    const asked = answerLeave(false)

    void router.push(`/classes/${PSU}`)
    await flushPromises()

    expect(asked()).toEqual(['Leave without saving?'])
    expect(router.currentRoute.value.params.id).toBe(CPU)
    const values = [...document.body.querySelectorAll('input')].map((input) => input.value)
    expect(values).toContain('Processor (renamed)')
  })
})

describe('the class editor after "Leave"', () => {
  it('never shows the discarded edits, neither while the next class loads nor on Back', async () => {
    const second = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation((id: string) =>
      id === CPU ? Promise.resolve(cls(CPU, 'Processor')) : second.promise,
    )
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/classes/:id', component: ClassEditorView },
        { path: '/:rest(.*)*', component: { template: '<p />' } },
      ],
    })
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = wrapper!.findAll('input').find((input) => input.element.value === 'Processor')
    await name!.setValue('Processor (renamed)')
    const asked = answerLeave(true)

    void router.push(`/classes/${PSU}`)
    await flushPromises()
    expect(asked()).toEqual(['Leave without saving?'])
    expect(router.currentRoute.value.params.id).toBe(PSU)
    const values = () => [...document.body.querySelectorAll('input')].map((input) => input.value)
    expect(values()).not.toContain('Processor (renamed)')
    // While B loads there is nothing to edit or save.
    expect(document.body.textContent).toContain('Loading…')
    expect(buttonNamed('Save changes')).toBeUndefined()

    router.back()
    await flushPromises()
    await new Promise((done) => setTimeout(done, 20))
    await flushPromises()
    // Back did not stop to ask about the edits already discarded.
    expect(asked()).toHaveLength(1)
    expect(router.currentRoute.value.params.id).toBe(CPU)
    expect(values()).toContain('Processor')
    expect(values()).not.toContain('Processor (renamed)')
  })
})

describe('the class editor saving', () => {
  const NEW = '019f0000-0000-7000-8000-0000000000c9'

  function classRouter() {
    return createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/classes/new', component: ClassEditorView },
        { path: '/classes/:id', component: ClassEditorView },
        { path: '/:rest(.*)*', component: { template: '<p />' } },
      ],
    })
  }

  it('keeps a class created before the page finished loading', async () => {
    const list = deferred<{ items: unknown[] }>()
    api.classes.mockReturnValue(list.promise)
    api.listThings.mockResolvedValue(empty)
    api.createClass.mockResolvedValue(cls(NEW, 'Drill'))
    const router = classRouter()
    await router.push('/classes/new')
    mountWithRouter(router)
    await flushPromises()
    await wrapper!.findAll('input')[0].setValue('Drill')
    buttonNamed('Create class')!.click()
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe(`/classes/${NEW}`)

    list.resolve({ items: [] })
    await flushPromises()

    expect(document.body.textContent).not.toContain('Something went wrong')
    expect([...document.body.querySelectorAll('input')].map((input) => input.value)).toContain(
      'Drill',
    )
  })

  it('does not put a save answer into the class opened meanwhile', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValue(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = wrapper!.findAll('input').find((input) => input.element.value === 'Processor')
    await name!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()

    saved.resolve(cls(CPU, 'Processor (renamed)'))
    await flushPromises()

    const values = [...document.body.querySelectorAll('input')].map((input) => input.value)
    expect(values).toContain('Power supply')
    expect(values).not.toContain('Processor (renamed)')
  })

  it('stays on the page the user went to when a create answers after it', async () => {
    const created = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.createClass.mockReturnValue(created.promise)
    const router = classRouter()
    await router.push('/classes/new')
    mountWithRouter(router)
    await flushPromises()
    await wrapper!.findAll('input')[0].setValue('Drill')
    buttonNamed('Create class')!.click()
    await flushPromises()
    await router.push('/things')
    await flushPromises()

    created.resolve(cls(NEW, 'Drill'))
    await flushPromises()

    expect(router.currentRoute.value.fullPath).toBe('/things')
  })

  it('says where the user is that a save left behind failed', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValue(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = wrapper!.findAll('input').find((input) => input.element.value === 'Processor')
    await name!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()

    saved.reject(new Error('503 Service Unavailable'))
    await flushPromises()

    expect(document.body.textContent).toContain(
      'The changes to Processor (renamed) could not be saved.',
    )
    expect(document.body.textContent).not.toContain('The class could not be saved')
  })

  it('says a create failed after the user left the editor', async () => {
    const created = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.createClass.mockReturnValue(created.promise)
    const router = classRouter()
    await router.push('/classes/new')
    mountWithRouter(router)
    await flushPromises()
    await wrapper!.findAll('input')[0].setValue('Drill')
    buttonNamed('Create class')!.click()
    await flushPromises()
    await router.push('/things')
    await flushPromises()

    created.reject(new Error('503 Service Unavailable'))
    await flushPromises()

    expect(document.body.textContent).toContain('Drill could not be created.')
  })

  it('asks before leaving the next class even while the last one still saves', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValue(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const first = wrapper!.findAll('input').find((input) => input.element.value === 'Processor')
    await first!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    const second = wrapper!.findAll('input').find((input) => input.element.value === 'Power supply')
    await second!.setValue('Power supply 750W')
    const asked = answerLeave(false)

    void router.push('/things')
    await flushPromises()

    expect(asked()).toEqual(['Leave without saving?'])
    expect(router.currentRoute.value.params.id).toBe(PSU)
  })

  it('shows a save that answers after going to another class and back', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    let server = cls(CPU, 'Processor')
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? server : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValue(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = wrapper!.findAll('input').find((input) => input.element.value === 'Processor')
    await name!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    await router.push(`/classes/${CPU}`)
    await flushPromises()

    server = cls(CPU, 'Processor (renamed)')
    saved.resolve(server)
    await flushPromises()

    const values = [...document.body.querySelectorAll('input')].map((input) => input.value)
    expect(values).toContain('Processor (renamed)')
  })

  it('keeps a delete answered after another class opened out of that class', async () => {
    const removed = deferred<{ ok: boolean }>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.deleteClass.mockReturnValue(removed.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    wrapper!.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'delete')
    await flushPromises()
    buttonNamed('Delete')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()

    removed.reject(new Error('503 Service Unavailable'))
    await flushPromises()

    expect(router.currentRoute.value.params.id).toBe(PSU)
    expect(document.body.textContent).toContain('Processor could not be deleted.')
  })

  it("does not show the last class's failed delete in the next class's delete dialog", async () => {
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.deleteClass.mockRejectedValue(new Error('Gateway said no'))
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    wrapper!.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'delete')
    await flushPromises()
    buttonNamed('Delete')!.click()
    await flushPromises()
    expect(document.body.textContent).toContain('Gateway said no')
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    // The dialog of the class left behind is closed on the next one, and
    // does not open again for it.
    expect(openDialogText()).not.toContain('Delete Processor?')
    expect(openDialogText()).not.toContain('Delete Power supply?')

    wrapper!.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'delete')
    await flushPromises()

    expect(openDialogText()).toContain('Delete Power supply?')
    expect(openDialogText()).not.toContain('Gateway said no')
  })

  it('stays on the next class when a delete left behind succeeds', async () => {
    const removed = deferred<{ ok: boolean }>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.deleteClass.mockReturnValue(removed.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    wrapper!.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'delete')
    await flushPromises()
    buttonNamed('Delete')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    // B's own delete is not busy with A's.
    wrapper!.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'delete')
    await flushPromises()
    expect(buttonNamed('Delete')!.getAttribute('aria-busy')).toBeNull()

    removed.resolve({ ok: true })
    await flushPromises()

    expect(router.currentRoute.value.params.id).toBe(PSU)
  })

  it('does not carry the "Remove fields in use?" question to the next class', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    const used = cls(CPU, 'Processor', [{ name: 'Cores', type: 'number' }])
    used.fields[0].values_count = 3
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? used : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValue(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    wrapper!.findComponent({ name: 'ClassFieldRow' }).vm.$emit('menu', 'delete')
    await flushPromises()
    buttonNamed('Save changes')!.click()
    await flushPromises()
    expect(document.body.textContent).toContain('Remove fields in use?')
    buttonNamed('Save and remove')!.click()
    await flushPromises()

    await router.push(`/classes/${PSU}`)
    await flushPromises()

    expect(openDialogText()).not.toContain('Remove fields in use?')
  })

  it('keeps edits made after coming back and says the earlier save landed', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValue(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = () =>
      wrapper!.findAll('input').find((input) => input.element.value.startsWith('Processor'))
    await name()!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    await router.push(`/classes/${CPU}`)
    await flushPromises()
    await name()!.setValue('Processor X')

    saved.resolve(cls(CPU, 'Processor (renamed)'))
    await flushPromises()

    expect(name()!.element.value).toBe('Processor X')
    // A notice on the page, not a toast: it stays while the user types.
    const notice = () =>
      wrapper!
        .findAllComponents({ name: 'InlineNotice' })
        .find((item) => item.text().includes('were saved meanwhile'))
    expect(notice()!.text()).toContain(
      'Your earlier changes to Processor (renamed) were saved meanwhile.',
    )

    // "Show saved version" drops the edits for what the server holds.
    api.getClass.mockResolvedValue(cls(CPU, 'Processor (renamed)'))
    buttonNamed('Show saved version')!.click()
    await flushPromises()
    expect(name()!.element.value).toBe('Processor (renamed)')
    expect(notice()).toBeUndefined()
  })

  it('takes the notice away once the form is saved over the earlier save', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValueOnce(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = () =>
      wrapper!.findAll('input').find((input) => input.element.value.startsWith('Processor'))
    await name()!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    await router.push(`/classes/${CPU}`)
    await flushPromises()
    await name()!.setValue('Processor X')
    saved.resolve(cls(CPU, 'Processor (renamed)'))
    await flushPromises()
    expect(document.body.textContent).toContain('were saved meanwhile')

    api.updateClass.mockResolvedValueOnce(cls(CPU, 'Processor X'))
    buttonNamed('Save changes')!.click()
    await flushPromises()

    expect(name()!.element.value).toBe('Processor X')
    expect(document.body.textContent).not.toContain('were saved meanwhile')
  })

  it('saves over the earlier save it said it replaces, not over the class it loaded', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    const at = (stamp: string) => ({ ...cls(CPU, 'Processor'), updated_at: stamp })
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? at('2026-10-19T10:00:00Z') : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValueOnce(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = () =>
      wrapper!.findAll('input').find((input) => input.element.value.startsWith('Processor'))
    await name()!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    await router.push(`/classes/${CPU}`)
    await flushPromises()
    await name()!.setValue('Processor X')
    saved.resolve({ ...cls(CPU, 'Processor (renamed)'), updated_at: '2026-10-19T10:02:00Z' })
    await flushPromises()

    api.updateClass.mockResolvedValueOnce(cls(CPU, 'Processor X'))
    buttonNamed('Save changes')!.click()
    await flushPromises()

    expect(api.updateClass).toHaveBeenLastCalledWith(
      CPU,
      expect.objectContaining({ name: 'Processor X', updated_at: '2026-10-19T10:02:00Z' }),
    )
  })

  it('says nothing when the form came back with the earlier save already in it', async () => {
    const saved = deferred<ReturnType<typeof cls>>()
    let cpu = cls(CPU, 'Processor')
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cpu : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockReturnValue(saved.promise)
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const name = () =>
      wrapper!.findAll('input').find((input) => input.element.value.startsWith('Processor'))
    await name()!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    // The save has landed on the server; its answer has not reached us yet.
    cpu = cls(CPU, 'Processor (renamed)')
    await router.push(`/classes/${CPU}`)
    await flushPromises()
    await name()!.setValue('Processor X')

    saved.resolve(cls(CPU, 'Processor (renamed)'))
    await flushPromises()

    expect(name()!.element.value).toBe('Processor X')
    expect(document.body.textContent).not.toContain('were saved meanwhile')
  })

  it("leaves the next class's save busy when the last class's save answers", async () => {
    const first = deferred<ReturnType<typeof cls>>()
    const second = deferred<ReturnType<typeof cls>>()
    api.classes.mockResolvedValue({ items: [] })
    api.listThings.mockResolvedValue(empty)
    api.getClass.mockImplementation(async (id: string) =>
      id === CPU ? cls(CPU, 'Processor') : cls(PSU, 'Power supply'),
    )
    api.updateClass.mockImplementation((id: string) =>
      id === CPU ? first.promise : second.promise,
    )
    const router = classRouter()
    await router.push(`/classes/${CPU}`)
    mountWithRouter(router)
    await flushPromises()
    const cpu = wrapper!.findAll('input').find((input) => input.element.value === 'Processor')
    await cpu!.setValue('Processor (renamed)')
    buttonNamed('Save changes')!.click()
    await flushPromises()
    await router.push(`/classes/${PSU}`)
    await flushPromises()
    const psu = wrapper!.findAll('input').find((input) => input.element.value === 'Power supply')
    await psu!.setValue('Power supply 750W')
    buttonNamed('Save changes')!.click()
    await flushPromises()

    first.resolve(cls(CPU, 'Processor (renamed)'))
    await flushPromises()

    expect(buttonNamed('Save changes')!.getAttribute('aria-busy')).toBe('true')
  })
})
