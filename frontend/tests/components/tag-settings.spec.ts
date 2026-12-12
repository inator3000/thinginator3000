// The Tags page's list, laid out as Classes: the workspace's tags as a tree,
// each a step in from the tag it sits under, its chip as a Thing shows it; a
// search that keeps the tags above a match; New tag in the header; a row
// (its chip) opens Things filtered by the tag; a ⋯ per row with Edit and Delete. Edit puts a tag under another (never under
// itself or a tag under it), or under a new tag typed in, and gives it an
// icon and a colour; Delete says what it takes the tag off first; a viewer
// has neither. What the server refuses (a sixth level) is said in the dialog.
// The page reads and writes the workspace it is of, and drops an answer for
// one left meanwhile.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const mocks = vi.hoisted(() => ({
  api: { tags: vi.fn(), createTag: vi.fn(), updateTag: vi.fn(), deleteTag: vi.fn() },
  success: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...mocks.api } }
})
vi.mock('@inator3000/ui-kit/v2', async (original) => ({
  ...(await original<typeof import('@inator3000/ui-kit/v2')>()),
  useToast: () => ({ success: mocks.success, error: vi.fn(), warning: vi.fn() }),
}))

import { ApiError } from '@inator3000/ui-kit/api'
import { workspaceStore } from '../../src/api/client'
import type { Tag } from '../../src/api/contracts'
import { resetTagLooks, tagColorCss, tagLook } from '../../src/lib/tagLooks'
import WorkspaceTags from '../../src/views/tags/WorkspaceTags.vue'

const id = (n: number) => `019f0000-0000-7000-8000-00000000000${n}`
const electronics: Tag = {
  id: id(1),
  name: 'Electronics',
  things_count: 0,
  parent_id: null,
  icon: 'laptop',
  color: 'blue',
}
const cables: Tag = {
  id: id(2),
  name: 'Cables',
  things_count: 3,
  parent_id: id(1),
  icon: null,
  color: null,
}
const usb: Tag = {
  id: id(3),
  name: 'USB',
  things_count: 1,
  parent_id: id(2),
  icon: null,
  color: null,
}
const garden: Tag = {
  id: id(4),
  name: 'Garden',
  things_count: 2,
  parent_id: null,
  icon: null,
  color: null,
}

let wrapper: ReturnType<typeof mount> | undefined
let host: ReturnType<typeof mount> | undefined

// Every read and write of the page goes to its workspace, whichever is active.
const pinned = (workspace = 'w1') => ({
  workspace: false,
  headers: { 'X-Workspace-ID': workspace },
})

beforeEach(() => {
  workspaceStore.sync({
    workspaces: [
      { id: 'w1', name: 'Home', kind: 'shared', role: 'owner' },
      { id: 'w2', name: 'Shed', kind: 'shared', role: 'owner' },
    ],
    default_workspace_id: 'w1',
  })
  workspaceStore.setActiveWorkspace('w1')
  resetTagLooks()
  mocks.api.tags.mockResolvedValue([cables, electronics, garden, usb])
  mocks.api.updateTag.mockImplementation(async (tagId: string, patch: Partial<Tag>) => ({
    ...[cables, electronics, garden, usb].find((tag) => tag.id === tagId),
    ...patch,
  }))
})

afterEach(() => {
  workspaceStore.clear()
  wrapper?.unmount()
  wrapper = undefined
  host?.unmount()
  host = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

let router: Router

async function open(canEdit = true) {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  await router.push('/tags')
  wrapper = mount(WorkspaceTags, {
    props: { id: 'w1', canEdit },
    attachTo: document.body,
    global: { plugins: [router] },
  })
  // Where a confirmation shows, as the app has it.
  host = mount(ConfirmHost, {
    attachTo: document.body,
    global: { stubs: { transition: false } },
  })
  await flushPromises()
  return wrapper
}

// How far in a row stands, in steps of the kit's row indent (22px).
const rows = () =>
  [...document.body.querySelectorAll<HTMLElement>('.t-tag-row')].map((row) => ({
    name: row.querySelector('.ik-chip')?.textContent?.trim(),
    depth: String(Number.parseFloat(row.style.getPropertyValue('--ik-row-indent')) / 22),
  }))

function button(label: string, within: ParentNode = document.body): HTMLButtonElement {
  const found = [...within.querySelectorAll<HTMLButtonElement>('button')].find(
    (candidate) =>
      candidate.getAttribute('aria-label') === label || candidate.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no button ${label}`)
  return found
}

/** A tag's ⋯ (its row's menu), opened: its rows, the ones the button controls. */
async function openMenu(name: string) {
  const trigger = document.body.querySelector<HTMLElement>(`[aria-label="${name} actions"]`)
  if (!trigger) throw new Error(`no menu of ${name}`)
  trigger.click()
  await flushPromises()
  const menu = document.getElementById(trigger.getAttribute('aria-controls') ?? '')
  return [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])]
}

async function choose(name: string, label: string) {
  const item = (await openMenu(name)).find((one) => one.textContent?.trim() === label)
  if (!item) throw new Error(`no ${label} in the menu of ${name}`)
  item.click()
  await flushPromises()
}

/** The open confirmation (a question asked before a Delete). */
const question = () =>
  [...document.body.querySelectorAll<HTMLElement>('dialog.ik-confirm[open]')].at(-1) ?? null
const answer = (label: string) => {
  const found = [...(question()?.querySelectorAll<HTMLButtonElement>('button') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no answer ${label}`)
  return found
}

// A colour of the Edit dialog: a native radio, named by its colour.
function swatch(label: string): HTMLInputElement {
  const found = dialog().querySelector<HTMLInputElement>(
    `input[type="radio"][aria-label="${label}"]`,
  )
  if (!found) throw new Error(`no colour ${label}`)
  return found
}

const dialog = () => {
  const open = [...document.body.querySelectorAll<HTMLElement>('dialog[open]')].at(-1)
  if (!open) throw new Error('no dialog is open')
  return open
}
const underField = () =>
  wrapper!
    .findAllComponents({ name: 'ComboBox' })
    .find((item) => item.find('input').attributes('aria-label') === 'Under')!

describe('Tags', () => {
  it('shows the tags as a tree, each under the tag it sits under', async () => {
    await open()
    expect(rows()).toEqual([
      { name: 'Electronics', depth: '0' },
      { name: 'Cables', depth: '1' },
      { name: 'USB', depth: '2' },
      { name: 'Garden', depth: '0' },
    ])
    // What the page read, every chip of the workspace draws.
    expect(tagLook('electronics')).toEqual({ icon: 'laptop', color: 'blue' })
    expect(mocks.api.tags).toHaveBeenCalledWith(pinned())
  })

  it('drops the tags of a workspace left while they load', async () => {
    const shedTool: Tag = { ...garden, id: id(8), name: 'Shed tools', icon: 'tools', color: 'red' }
    let homeAnswer: (tags: Tag[]) => void = () => undefined
    mocks.api.tags.mockImplementation((init: ReturnType<typeof pinned>) =>
      init.headers['X-Workspace-ID'] === 'w1'
        ? new Promise<Tag[]>((done) => {
            homeAnswer = done
          })
        : Promise.resolve([shedTool]),
    )
    await open()
    // Switched to the shed before the home tags came back.
    workspaceStore.setActiveWorkspace('w2')
    await wrapper!.setProps({ id: 'w2' })
    await flushPromises()
    homeAnswer([cables, electronics, garden, usb])
    await flushPromises()

    expect(rows()).toEqual([{ name: 'Shed tools', depth: '0' }])
    expect(tagLook('shed tools')).toEqual({ icon: 'tools', color: 'red' })
    expect(tagLook('electronics')).toBeNull()
  })

  it('shows no error for a workspace left before its tags failed to load', async () => {
    let homeFailure: (error: Error) => void = () => undefined
    let shedAnswer: (tags: Tag[]) => void = () => undefined
    mocks.api.tags.mockImplementation((init: ReturnType<typeof pinned>) =>
      init.headers['X-Workspace-ID'] === 'w1'
        ? new Promise<Tag[]>((_done, fail) => {
            homeFailure = fail
          })
        : new Promise<Tag[]>((done) => {
            shedAnswer = done
          }),
    )
    await open()
    workspaceStore.setActiveWorkspace('w2')
    await wrapper!.setProps({ id: 'w2' })
    await flushPromises()
    // The home read fails while the shed's is still on its way.
    homeFailure(Object.assign(new Error('Network down'), { status: 0 }))
    await flushPromises()
    expect(document.body.textContent).not.toContain('Network down')
    expect(document.body.textContent).not.toContain('Try again')

    shedAnswer([garden])
    await flushPromises()
    expect(rows()).toEqual([{ name: 'Garden', depth: '0' }])
  })

  it('keeps chips off the tags of a workspace switched away from after the page closed', async () => {
    // A switch replaces Settings' page: the old one is gone when its answer comes.
    let homeAnswer: (tags: Tag[]) => void = () => undefined
    mocks.api.tags.mockImplementation(
      () =>
        new Promise<Tag[]>((done) => {
          homeAnswer = done
        }),
    )
    await open()
    wrapper!.unmount()
    wrapper = undefined
    workspaceStore.setActiveWorkspace('w2')
    homeAnswer([cables, electronics, garden, usb])
    await flushPromises()

    expect(tagLook('electronics')).toBeNull()
  })

  it('never offers a tag itself or a tag under it to go under', async () => {
    await open()
    await choose('Cables', 'Edit')
    expect(underField().props('options')).toEqual([
      { label: 'Electronics', value: id(1) },
      { label: 'Garden', value: id(4) },
    ])
    expect(underField().props('modelValue')).toBe(id(1))
  })

  // American English, as everywhere in the app: the swatches are a "Color"
  // group, the empty one "No color".
  it('names the swatches Color, the empty one No color', async () => {
    await open()
    await choose('Garden', 'Edit')
    const group = swatch('No color').closest('fieldset')
    expect(group?.querySelector('legend')?.textContent).toContain('Color')
  })

  it('saves a colour and an icon, and only what changed', async () => {
    await open()
    await choose('Garden', 'Edit')
    wrapper!.findComponent({ name: 'IconPicker' }).vm.$emit('update:modelValue', 'tools')
    await flushPromises()
    swatch('Green').click()
    await flushPromises()
    // The chip in the dialog shows it before it is saved.
    const preview = dialog().querySelector<HTMLElement>('.t-tag-preview .ik-chip')
    expect(preview?.style.getPropertyValue('--ik-chip-color')).toBe(tagColorCss('green'))
    expect(swatch('Green').checked).toBe(true)
    expect(swatch('No color').checked).toBe(false)
    button('Save', dialog()).click()
    await flushPromises()

    expect(mocks.api.updateTag).toHaveBeenCalledWith(
      id(4),
      { icon: 'tools', color: 'green' },
      pinned(),
    )
    expect(mocks.success).toHaveBeenCalledWith('Tag saved')
    // The list is read again.
    expect(mocks.api.tags).toHaveBeenCalledTimes(2)
  })

  it('takes a colour away and puts a tag at the top', async () => {
    await open()
    await choose('Electronics', 'Edit')
    swatch('No color').click()
    await flushPromises()
    button('Save', dialog()).click()
    await flushPromises()
    expect(mocks.api.updateTag).toHaveBeenCalledWith(id(1), { color: null }, pinned())

    await choose('Cables', 'Edit')
    underField().vm.$emit('update:modelValue', null)
    await flushPromises()
    button('Save', dialog()).click()
    await flushPromises()
    expect(mocks.api.updateTag).toHaveBeenLastCalledWith(id(2), { parent_id: null }, pinned())
  })

  it('puts a tag under a new tag typed in', async () => {
    mocks.api.createTag.mockResolvedValue({ ...garden, id: id(9), name: 'Outdoor' })
    await open()
    await choose('Garden', 'Edit')
    const input = underField().find('input')
    await input.setValue('Outdoor')
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    button('Save', dialog()).click()
    await flushPromises()

    expect(mocks.api.createTag).toHaveBeenCalledWith({ name: 'Outdoor' }, pinned())
    expect(mocks.api.updateTag).toHaveBeenCalledWith(id(4), { parent_id: id(9) }, pinned())
  })

  it('says what the server refused and keeps the dialog open', async () => {
    mocks.api.updateTag.mockRejectedValue(
      Object.assign(new Error('Tags go at most 5 levels deep'), {
        status: 409,
        detail: { code: 'tag.too_deep', message: 'Tags go at most 5 levels deep' },
      }),
    )
    await open()
    await choose('Garden', 'Edit')
    underField().vm.$emit('update:modelValue', id(3))
    await flushPromises()
    button('Save', dialog()).click()
    await flushPromises()

    expect(dialog().textContent).toContain('Tags go at most 5 levels deep')
    expect(mocks.success).not.toHaveBeenCalled()
  })

  it('lets a viewer see the tags without changing them', async () => {
    await open(false)
    expect(rows()).toHaveLength(4)
    expect(document.body.querySelector('[aria-label="Garden actions"]')).toBeNull()
    expect(() => button('New tag')).toThrow()
    // A viewer's row opens the tag's Things too, and offers no Edit.
    expect(document.body.querySelector('.t-tag-row button.ik-row__main')).toBeNull()
    expect(document.body.querySelector('.t-tag-row a.ik-row__main')).not.toBeNull()
  })
})

/** The server's 409 with its code and words. */
const conflict = (code: string, message: string) =>
  new ApiError(new Response(null, { status: 409 }), message, { detail: { code, message } })

describe('Tags as Classes has them', () => {
  const search = async (text: string) => {
    const input = document.body.querySelector<HTMLInputElement>('input[aria-label="Search tags"]')
    if (!input) throw new Error('no search')
    input.value = text
    input.dispatchEvent(new Event('input'))
    await flushPromises()
  }
  const quiet = () =>
    [...document.body.querySelectorAll('.t-tag-row--context .ik-chip')].map((chip) =>
      chip.textContent?.trim(),
    )

  it('finds a tag by its name, with the tags above it shown quiet', async () => {
    await open()
    await search('us')
    expect(rows()).toEqual([
      { name: 'Electronics', depth: '0' },
      { name: 'Cables', depth: '1' },
      { name: 'USB', depth: '2' },
    ])
    expect(quiet()).toEqual(['Electronics', 'Cables'])
    await search('')
    expect(rows()).toHaveLength(4)
    expect(quiet()).toEqual([])
  })

  it('says when no tag matches', async () => {
    await open()
    await search('kettle')
    expect(rows()).toEqual([])
    expect(document.body.textContent).toContain('No tag matches')
  })

  it('opens Things filtered by a tag from its chip, as a Thing’s tag chip does', async () => {
    await open()
    const row = [...document.body.querySelectorAll<HTMLElement>('.t-tag-row')].find(
      (one) => one.querySelector('.ik-chip')?.textContent?.trim() === 'Garden',
    )
    const link = row?.querySelector<HTMLAnchorElement>('a.ik-row__main')
    expect(link?.getAttribute('href')).toBe('/things?tag=Garden')
    expect(link?.getAttribute('aria-label')).toBe('Things tagged Garden, 2 things of its own')
    // A tag only others sit under opens their things: not announced as empty.
    const parent = document.body.querySelectorAll<HTMLElement>('.t-tag-row a.ik-row__main')[0]
    expect(parent?.getAttribute('aria-label')).toBe('Things tagged Electronics')
    row?.querySelector<HTMLElement>('.ik-chip')?.click()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/things')
    expect(router.currentRoute.value.query).toEqual({ tag: 'Garden' })
    // Nothing opened to edit on the way.
    expect(document.body.querySelector('dialog[open]')).toBeNull()
  })

  it('still edits a tag from its ⋯', async () => {
    await open()
    await choose('Garden', 'Edit')
    expect(dialog().textContent).toContain('Edit tag')
    expect(dialog().textContent).toContain('Garden')
    expect(router.currentRoute.value.path).toBe('/tags')
  })

  it('says no hint above the list', async () => {
    await open()
    expect(document.body.textContent).not.toContain('Put a tag under another')
  })

  it('offers Edit and Delete in each row’s ⋯', async () => {
    await open()
    const items = await openMenu('Cables')
    expect(items.map((one) => one.textContent?.trim())).toEqual(['Edit', 'Delete'])
  })

  it('asks before deleting a tag things have, saying how many, then deletes it', async () => {
    mocks.api.deleteTag.mockResolvedValue({ things_count: 3, moved_up: 1 })
    await open()
    await choose('Cables', 'Delete')
    expect(question()?.textContent).toContain('Remove from 3 things and delete?')
    expect(question()?.textContent).toContain('The tag under it moves up under “Electronics”.')
    expect(mocks.api.deleteTag).not.toHaveBeenCalled()

    mocks.api.tags.mockResolvedValue([electronics, garden, { ...usb, parent_id: id(1) }])
    answer('Remove and delete').click()
    await flushPromises()
    // With the count the question named: the server deletes nothing for another.
    expect(mocks.api.deleteTag).toHaveBeenCalledWith(id(2), 3, pinned())
    expect(mocks.success).toHaveBeenCalledWith('“Cables” deleted and taken off 3 things')
    expect(rows()).toEqual([
      { name: 'Electronics', depth: '0' },
      { name: 'USB', depth: '1' },
      { name: 'Garden', depth: '0' },
    ])
  })

  it('deletes nothing when the question is cancelled', async () => {
    await open()
    await choose('Garden', 'Delete')
    answer('Cancel').click()
    await flushPromises()
    expect(mocks.api.deleteTag).not.toHaveBeenCalled()
    expect(rows()).toHaveLength(4)
  })

  it('asks plainly about a tag no thing has', async () => {
    mocks.api.deleteTag.mockResolvedValue({ things_count: 0, moved_up: 1 })
    await open()
    await choose('Electronics', 'Delete')
    expect(question()?.textContent).toContain('Delete “Electronics”?')
    expect(question()?.textContent).toContain('No thing has “Electronics”.')
    expect(question()?.textContent).toContain('The tag under it moves up to the top.')
    answer('Delete').click()
    await flushPromises()
    expect(mocks.api.deleteTag).toHaveBeenCalledWith(id(1), 0, pinned())
  })

  it('makes a new tag from the header, and not one of a name a tag has', async () => {
    mocks.api.createTag.mockResolvedValue({ ...garden, id: id(9), name: 'Spares' })
    await open()
    button('New tag').click()
    await flushPromises()
    expect(dialog().textContent).toContain('New tag')
    const name = dialog().querySelector<HTMLInputElement>('input[aria-label="Name"]')
    if (!name) throw new Error('no name field')
    name.value = 'garden'
    name.dispatchEvent(new Event('input'))
    await flushPromises()
    expect(dialog().textContent).toContain('There is a tag “Garden” already')
    expect(button('Create', dialog()).disabled).toBe(true)

    // A name the server takes as new (a full-width Ｇ) is not blocked.
    name.value = 'Ｇarden'
    name.dispatchEvent(new Event('input'))
    await flushPromises()
    expect(dialog().textContent).not.toContain('already')
    expect(button('Create', dialog()).disabled).toBe(false)

    name.value = 'Spares'
    name.dispatchEvent(new Event('input'))
    await flushPromises()
    button('Create', dialog()).click()
    await flushPromises()
    expect(mocks.api.createTag).toHaveBeenCalledWith(
      { name: 'Spares', parent_id: null, icon: null, color: null, create_only: true },
      pinned(),
    )
    expect(mocks.success).toHaveBeenCalledWith('Tag created')
  })

  it('asks again with the number now when more things got the tag meanwhile', async () => {
    mocks.api.deleteTag
      .mockRejectedValueOnce(
        conflict('tag.things_changed', '5 things have the tag now, not as many as were counted'),
      )
      .mockResolvedValueOnce({ things_count: 5, moved_up: 0 })
    await open()
    await choose('Garden', 'Delete')
    expect(question()?.textContent).toContain('Remove from 2 things and delete?')
    mocks.api.tags.mockResolvedValue([cables, electronics, { ...garden, things_count: 5 }, usb])
    answer('Remove and delete').click()
    await flushPromises()
    expect(question()?.textContent).toContain('Remove from 5 things and delete?')
    answer('Remove and delete').click()
    await flushPromises()
    expect(mocks.api.deleteTag).toHaveBeenNthCalledWith(1, id(4), 2, pinned())
    expect(mocks.api.deleteTag).toHaveBeenNthCalledWith(2, id(4), 5, pinned())
  })

  it('says so in the Name field when the server has a tag of that name', async () => {
    mocks.api.createTag.mockRejectedValue(
      conflict('tag.name_taken', 'There is a tag “Straße” already'),
    )
    await open()
    button('New tag').click()
    await flushPromises()
    const name = dialog().querySelector<HTMLInputElement>('input[aria-label="Name"]')!
    name.value = 'STRASSE'
    name.dispatchEvent(new Event('input'))
    await flushPromises()
    button('Create', dialog()).click()
    await flushPromises()
    expect(dialog().textContent).toContain('There is a tag “Straße” already')
    expect(button('Create', dialog()).disabled).toBe(true)
    expect(mocks.success).not.toHaveBeenCalled()
  })
})
