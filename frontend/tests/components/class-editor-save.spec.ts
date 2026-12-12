// Save on the class editor with a field it refuses further down the page: the
// first marked field comes into view, its error with it, and takes focus, so
// Save never looks as if it did nothing. And how slots work is behind an ⓘ
// beside Fields, not a long notice beside the form.
import { clearToasts, Toaster } from '@inator3000/ui-kit/v2'
import { ApiError } from '@inator3000/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  getClass: vi.fn(),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  updateClass: vi.fn(),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false, total: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import { asRole, inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

const SERVER = '019f0000-0000-7000-8000-0000000000c1'
const field = (n: number, name: string) => ({
  id: `019f0000-0000-7000-8000-0000000000f${n}`,
  name,
  type: 'text',
  unit: null,
  required: false,
  min: 0,
  max: null,
  accepts_classes: [],
  values_count: 0,
  slotted_count: 0,
})
const server = {
  id: SERVER,
  name: 'Server',
  description: null,
  fields: [field(1, 'Hostname'), field(2, 'Rack units'), field(3, 'Form factor')],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
})

async function openEditor() {
  api.getClass.mockResolvedValue(server)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${SERVER}`)
  wrapper = mount(
    { components: { Toaster }, template: '<router-view /><Toaster />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const input = (label: string) =>
  document.body.querySelector<HTMLInputElement>(`input[aria-label="${label}"]`)!

async function type(target: HTMLInputElement, value: string) {
  target.value = value
  target.dispatchEvent(new Event('input'))
  await flushPromises()
}

const toasts = () =>
  [...document.body.querySelectorAll('.ik-toast__text')].map((el) => el.textContent?.trim())

async function press(name: string) {
  const button = [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === name,
  )
  if (!button) throw new Error(`no ${name} button`)
  button.click()
  await flushPromises()
}

describe('Save changes with a refused field', () => {
  it('scrolls to the first marked field and focuses it, its error shown', async () => {
    const scrolled: Element[] = []
    vi.spyOn(HTMLElement.prototype, 'scrollIntoView').mockImplementation(function (
      this: HTMLElement,
    ) {
      scrolled.push(this)
    })
    await openEditor()
    // The third field, the lowest on the page, loses its name; the second too.
    await type(input('Field 3 name'), '')
    await type(input('Field 2 name'), '')

    await press('Save changes')

    expect(api.updateClass).not.toHaveBeenCalled()
    const marked = document.body.querySelector('.ik-field--invalid')!
    expect(marked.contains(input('Field 2 name'))).toBe(true)
    expect(scrolled).toEqual([marked])
    expect(document.activeElement).toBe(input('Field 2 name'))
    expect(marked.querySelector('[role="alert"]')?.textContent?.trim()).toBeTruthy()
  })

  it('says in a toast that it did not save, how many things stop it, and the first', async () => {
    await openEditor()
    await type(input('Field 3 name'), '')
    await type(input('Field 2 name'), '')

    await press('Save changes')

    expect(api.updateClass).not.toHaveBeenCalled()
    expect(toasts()).toEqual(['Not saved: 2 things to fix. Field 2: Name the field'])
  })

  it('says why in a toast for a refused name template too', async () => {
    await openEditor()
    await type(
      document.body.querySelector<HTMLInputElement>('[data-testid="name-template"] input')!,
      '{Rpm}',
    )

    await press('Save changes')

    expect(api.updateClass).not.toHaveBeenCalled()
    expect(toasts()).toEqual(['Not saved. Name template: {Rpm} is not a field of this class'])
  })

  it('pressed again, says it once, not a pile of the same toast', async () => {
    await openEditor()
    await type(input('Field 2 name'), '')

    await press('Save changes')
    await press('Save changes')
    await press('Save changes')

    expect(toasts()).toEqual(['Not saved. Field 2: Name the field'])
  })

  it('saves as before when nothing is refused', async () => {
    api.updateClass.mockResolvedValue(server)
    await openEditor()
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')
    expect(api.updateClass).toHaveBeenCalledOnce()
  })
})

describe('how slots work', () => {
  it('is a tip beside Fields, not a notice beside the form', async () => {
    await openEditor()
    // Nowhere on the page but in the tip.
    const page = document.body.cloneNode(true) as HTMLElement
    for (const tip of page.querySelectorAll('[role="tooltip"]')) tip.remove()
    expect(page.textContent).not.toContain('draw placeholders')
    const about = document.body.querySelector<HTMLElement>('[aria-label="About fields"]')
    expect(about?.closest('.ik-card__header')?.textContent).toContain('Fields')
    about!.focus()
    about!.click()
    await flushPromises()
    expect(document.body.querySelector('[role="tooltip"]')?.textContent).toContain(
      'Only required slots draw placeholders',
    )
  })
})

describe('the Save button', () => {
  it('says the class is saved once the server has it', async () => {
    api.updateClass.mockResolvedValue({ ...server, name: 'Server' })
    await openEditor()
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')
    expect(document.body.textContent).toContain('Server saved')
  })

  it('brings a refusal into view, focused, in words a viewer can act on', async () => {
    const scrolled: Element[] = []
    vi.spyOn(HTMLElement.prototype, 'scrollIntoView').mockImplementation(function (
      this: HTMLElement,
    ) {
      scrolled.push(this)
    })
    api.updateClass.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 403 }),
        'Workspace role does not permit this operation',
        {
          detail: {
            code: 'workspace_read_only',
            message: 'Workspace role does not permit this operation',
          },
        },
        'PATCH',
      ),
    )
    await openEditor()
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')

    const notice = document.body.querySelector<HTMLElement>('.ik-notice--error')
    expect(notice?.textContent).toContain('You can view this workspace but not edit it.')
    expect(scrolled).toContain(notice)
    expect(document.activeElement).toBe(notice)
    expect(document.body.textContent).not.toContain('Server saved')
  })

  it('keeps the server’s own words for any other refusal', async () => {
    api.updateClass.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 409 }),
        'A class named Server exists',
        null,
        'PATCH',
      ),
    )
    await openEditor()
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')
    expect(document.body.querySelector('.ik-notice--error')?.textContent).toContain(
      'A class named Server exists',
    )
  })
})

describe('a class changed meanwhile', () => {
  const stale = () =>
    new ApiError(
      new Response(null, { status: 409 }),
      'The class changed meanwhile: it is not the one this was edited from',
      { detail: { code: 'class.stale', message: 'The class changed meanwhile' } },
      'PUT',
    )

  it('is saved over only from the class the form read', async () => {
    api.updateClass.mockResolvedValue({ ...server, updated_at: '2026-10-19T10:01:00Z' })
    await openEditor()
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')
    expect(api.updateClass).toHaveBeenCalledWith(
      SERVER,
      expect.objectContaining({ name: 'Server', updated_at: '2026-10-19T10:00:00Z' }),
    )
  })

  it('is shown as it is now, saying the changes were not saved', async () => {
    await openEditor()
    // Another tab added a field, and Things fill it.
    const now = {
      ...server,
      updated_at: '2026-10-19T10:05:00Z',
      fields: [...server.fields, { ...field(4, 'Serial of board'), values_count: 2 }],
    }
    api.getClass.mockResolvedValue(now)
    api.updateClass.mockRejectedValue(stale())
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')

    expect(api.getClass).toHaveBeenCalledTimes(2)
    expect(input('Field 4 name').value).toBe('Serial of board')
    expect(input('Field 1 name').value).toBe('Hostname')
    expect(document.body.querySelector('.ik-notice--error')?.textContent).toContain(
      'Someone changed this class meanwhile: here it is as it is now. Your changes were not saved.',
    )
    expect(document.body.textContent).not.toContain('Server saved')
    // Made again on the class as it is now, the save goes with that class's updated_at.
    api.updateClass.mockResolvedValue(now)
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')
    expect(api.updateClass).toHaveBeenLastCalledWith(
      SERVER,
      expect.objectContaining({ updated_at: '2026-10-19T10:05:00Z' }),
    )
  })

  it('says the class could not be shown as it is now when reading it again fails', async () => {
    await openEditor()
    api.getClass.mockRejectedValue(new TypeError('Failed to fetch'))
    api.updateClass.mockRejectedValue(stale())
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')

    expect(api.getClass).toHaveBeenCalledTimes(2)
    const notice = document.body.querySelector('.ik-notice--error')?.textContent ?? ''
    expect(notice).toContain(
      'Someone changed this class meanwhile, so your changes were not saved.',
    )
    expect(notice).toContain('Reload the page')
    expect(notice).not.toContain('here it is as it is now')
  })

  it('keeps the edits for any other conflict', async () => {
    await openEditor()
    api.updateClass.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 409 }),
        'Another class already has this name',
        { detail: { code: 'class.name_taken', message: 'Another class already has this name' } },
        'PUT',
      ),
    )
    await type(input('Field 1 name'), 'Host')
    await press('Save changes')
    expect(api.getClass).toHaveBeenCalledOnce()
    expect(input('Field 1 name').value).toBe('Host')
    expect(document.body.querySelector('.ik-notice--error')?.textContent).toContain(
      'Another class already has this name',
    )
  })
})

describe('a viewer of the workspace', () => {
  it('reads the class: no Save, no ⋮, the form shut, and why', async () => {
    asRole('viewer')
    await openEditor()
    const buttons = [...document.body.querySelectorAll('button')].map((node) =>
      node.textContent?.trim(),
    )
    expect(buttons).not.toContain('Save changes')
    expect(document.body.querySelector('[aria-label="Class actions"]')).toBeNull()
    expect(input('Field 1 name').closest('fieldset')?.disabled).toBe(true)
    expect(document.body.querySelector('[aria-label="Move Hostname"]')).toBeNull()
    expect(document.body.textContent).not.toContain('Add field')
    expect(document.body.textContent).toContain('You can view this workspace but not edit it.')
  })
})

// Copy or follow offers the fields of the workspace's other classes: the
// editor hands them over from its list of classes, this one left out.
describe('Copy or follow on the class editor', () => {
  it('copies values from a field of another class, saved with the class', async () => {
    const rack = {
      ...server,
      id: '019f0000-0000-7000-8000-0000000000c2',
      name: 'Rack',
      fields: [{ ...field(9, 'Site'), follows: null }],
    }
    api.classes.mockResolvedValue({ items: [server, rack] })
    api.updateClass.mockResolvedValue(server)
    await openEditor()
    const trigger = document.body.querySelectorAll(
      'button.ik-action-menu__trigger[aria-label="Field actions"]',
    )[2] as HTMLElement
    trigger.click()
    await flushPromises()
    const items = document.getElementById(trigger.getAttribute('aria-controls') ?? '')
    ;[...(items?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])]
      .find((item) => item.textContent?.trim() === 'Copy or follow…')
      ?.click()
    await flushPromises()
    const from = document.body.querySelector<HTMLSelectElement>(
      '[aria-label="Copy or follow from"]',
    )!
    const groups = [...from.querySelectorAll('optgroup')].map((group) => group.label)
    // Its own class once, as the editor has it; Rack beside it.
    expect(groups.filter((label) => label === 'Server')).toHaveLength(1)
    expect(groups).toContain('Rack')
    from.value = [...from.options].find((option) => option.text === 'Rack → Site')?.value ?? ''
    from.dispatchEvent(new Event('change'))
    await flushPromises()
    const copy = [...document.body.querySelectorAll('.ik-toggle-field')]
      .find((node) => node.textContent?.includes('Copy values now'))
      ?.querySelector('input')
    copy?.click()
    await flushPromises()
    await press('Done')
    await press('Save changes')
    expect(api.updateClass.mock.calls[0]?.[1].fields[2]).toMatchObject({
      name: 'Form factor',
      copy_values_from: { field_id: rack.fields[0]?.id, column: null },
    })
  })
  // A built-in class's custom fields are sources too, under their block
  // beside its own fields ("Details → Firmware" after "Details → Serial number").
  it("copies and follows a built-in class's custom field", async () => {
    api.builtinClasses.mockResolvedValue({
      items: [
        {
          key: 'details',
          name: 'Details',
          things_count: 3,
          fields: [],
          custom_fields: [{ ...field(8, 'Firmware'), follows: null }],
          order: [],
          hidden_fields: [],
          updated_at: null,
        },
      ],
    })
    api.updateClass.mockResolvedValue(server)
    await openEditor()
    const trigger = document.body.querySelectorAll(
      'button.ik-action-menu__trigger[aria-label="Field actions"]',
    )[0] as HTMLElement
    trigger.click()
    await flushPromises()
    const items = document.getElementById(trigger.getAttribute('aria-controls') ?? '')
    ;[...(items?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])]
      .find((item) => item.textContent?.trim() === 'Copy or follow…')
      ?.click()
    await flushPromises()
    const from = document.body.querySelector<HTMLSelectElement>(
      '[aria-label="Copy or follow from"]',
    )!
    const details = [...from.querySelectorAll('optgroup')].find(
      (group) => group.label === 'Details',
    )
    expect([...(details?.querySelectorAll('option') ?? [])].map((option) => option.text)).toEqual([
      'Details → Manufacturer',
      'Details → Model',
      'Details → Serial number',
      'Details → Firmware',
    ])
    from.value =
      [...from.options].find((option) => option.text === 'Details → Firmware')?.value ?? ''
    from.dispatchEvent(new Event('change'))
    await flushPromises()
    for (const name of ['Copy values now', 'Follow'])
      [...document.body.querySelectorAll('.ik-toggle-field')]
        .find((node) => node.querySelector('.ik-toggle-field__label')?.textContent?.trim() === name)
        ?.querySelector('input')
        ?.click()
    await flushPromises()
    await press('Done')
    await press('Save changes')
    const firmware = field(8, 'Firmware').id
    expect(api.updateClass.mock.calls[0]?.[1].fields[0]).toMatchObject({
      name: 'Hostname',
      follows: { field_id: firmware, column: null },
      copy_values_from: { field_id: firmware, column: null },
    })
  })
})

describe('a counted class (consumables)', () => {
  const counted = () =>
    [...document.body.querySelectorAll<HTMLLabelElement>('label')]
      .find((node) => node.textContent?.includes('Counted'))
      ?.querySelector<HTMLInputElement>('input[type="checkbox"]')

  it('is saved with counted when Counted is ticked', async () => {
    api.updateClass.mockResolvedValue({ ...server, counted: true })
    await openEditor()
    expect(counted()?.checked).toBe(false)
    counted()?.click()
    await flushPromises()
    await press('Save changes')

    expect(api.updateClass).toHaveBeenCalledOnce()
    expect(api.updateClass.mock.calls[0]?.[1]).toMatchObject({ counted: true })
  })

  it('is counted, and cannot be unticked, when the class it extends is', async () => {
    const PARENT = '019f0000-0000-7000-8000-0000000000c2'
    const consumable = { ...server, id: PARENT, name: 'Consumable', counted: true, parent: null }
    api.classes.mockResolvedValue({ items: [consumable] } as never)
    api.getClass.mockResolvedValue({ ...server, parent: { id: PARENT, name: 'Consumable' } })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/classes/:id', component: ClassEditorView }],
    })
    await router.push(`/classes/${SERVER}`)
    wrapper = mount(
      { components: { Toaster }, template: '<router-view /><Toaster />' },
      { attachTo: document.body, global: { plugins: [router, createPinia()] } },
    )
    await flushPromises()

    expect(counted()?.checked).toBe(true)
    expect(counted()?.disabled).toBe(true)
    expect(document.body.textContent).toContain('Counted, as the class it extends is')
  })
})
