// Settings → Workspace: a new workspace, the workspace's General page (the
// kit's, with Thinginator's rows and delete) as its owner and as a viewer sees
// it, and its member invites. The real API client runs; only the network
// under it is replaced, so the tests see the requests the app sends.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher, success: vi.fn(), error: vi.fn(), warning: vi.fn() }
})

vi.mock('@inator3000/ui-kit/v2', async (original) => ({
  ...(await original<typeof import('@inator3000/ui-kit/v2')>()),
  useToast: () => ({ success: mocks.success, error: mocks.error, warning: mocks.warning }),
}))

import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { setTokensFromResponse, type User, type WorkspaceDetail } from '../../src/api/client'
import NewWorkspaceModal from '../../src/components/NewWorkspaceModal.vue'
import { GENERAL_ANCHORS } from '../../src/lib/settingsLinks'
import { useAuthStore } from '../../src/stores/auth'
import MemberInvites from '../../src/views/settings/MemberInvites.vue'
import WorkspaceGeneral from '../../src/views/settings/WorkspaceGeneral.vue'
import { openSettings } from './settings-support'

const home = {
  id: '019f71aa-0000-7000-8000-0000000000a1',
  name: 'Home',
  kind: 'personal',
  role: 'owner',
}
const office = {
  id: '019f71aa-0000-7000-8000-0000000000a2',
  name: 'Office',
  kind: 'shared',
  role: 'owner',
}
const garage = {
  id: '019f71aa-0000-7000-8000-0000000000a3',
  name: 'Garage',
  kind: 'shared',
  role: 'owner',
}

function user(workspaces: object[]): User {
  return {
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'jordan',
    email: null,
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces,
    default_workspace_id: home.id,
  } as unknown as User
}

function detail(over: Partial<WorkspaceDetail> = {}): WorkspaceDetail {
  return {
    id: office.id,
    name: 'Office',
    kind: 'shared',
    role: 'owner',
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned',
    default_classes: [],
    created_at: '2026-10-01T10:00:00Z',
    contents: { things: 214, classes: 9, photos: 30, documents: 2, file_bytes: 0 },
    members: [
      {
        user_id: '019f71aa-0000-7000-8000-000000000001',
        username: 'jordan',
        role: 'owner',
        joined_at: '2026-10-01T10:00:00Z',
        last_seen: '2026-11-14T10:00:00Z',
        you: true,
        personal_owner: false,
        can_remove: false,
        can_change_role: false,
        reasons: { remove: 'That’s you: leave from General', change_role: null },
      },
      {
        user_id: '019f71aa-0000-7000-8000-000000000002',
        username: 'casey',
        role: 'editor',
        joined_at: '2026-10-02T10:00:00Z',
        last_seen: null,
        you: false,
        personal_owner: false,
        can_remove: true,
        can_change_role: true,
        reasons: { remove: null, change_role: null },
      },
    ],
    invites: [],
    leave_blocked: 'last_owner',
    delete_blocked: null,
    ...over,
  }
}

function toRequest([input, init]: unknown[]): Request {
  const url = input instanceof Request ? input.url : String(input)
  return new Request(new URL(url, 'https://thing.example.test'), init as RequestInit)
}

const sent = () => mocks.fetcher.mock.calls.map(toRequest)
const path = (request: Request) => new URL(request.url).pathname

function answer(routes: Record<string, (request: Request) => Response>) {
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = toRequest([input, init])
    const route = routes[`${request.method} ${path(request)}`]
    return route ? route(request) : new Response(null, { status: 404 })
  })
}

function dialog(): HTMLElement {
  const found = document.body.querySelector<HTMLElement>('dialog[open]')
  if (!found) throw new Error('no dialog is open')
  return found
}

function button(label: string, scope: ParentNode = document.body): HTMLButtonElement {
  const found = [...scope.querySelectorAll('button')].find(
    (candidate) => candidate.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no ${label} button`)
  return found
}

async function fill(field: HTMLInputElement | null | undefined, value: string) {
  if (!field) throw new Error('no such field')
  field.value = value
  field.dispatchEvent(new Event('input'))
  await flushPromises()
}

// A row by its label as it is read out: what is aria-hidden (an avatar's letter) is not part of it.
function spoken(element: Element | null): string {
  if (!element) return ''
  const copy = element.cloneNode(true) as Element
  for (const hidden of copy.querySelectorAll('[aria-hidden="true"]')) hidden.remove()
  return copy.textContent?.trim() ?? ''
}

/** "variant tone" of a rendered kit Button (`ik-button--{variant}`, `ik-button--{tone}`). */
function look(found: HTMLElement): string {
  const of = (names: string[]) =>
    names.find((name) => found.classList.contains(`ik-button--${name}`))
  return `${of(['primary', 'soft', 'quiet'])} ${of(['neutral', 'danger'])}`
}

function row(label: string): HTMLElement {
  const found = [...document.body.querySelectorAll<HTMLElement>('.ik-settings-row')].find((one) =>
    spoken(one.querySelector('.ik-settings-row__label')).startsWith(label),
  )
  if (!found) throw new Error(`no ${label} row`)
  return found
}

let wrapper: ReturnType<typeof mount> | null = null

function router() {
  const memory = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<p>home</p>' } },
      { path: '/settings/:rest(.*)*', component: { template: '<p>settings</p>' } },
      { path: '/labels', component: { template: '<p>labels</p>' } },
    ],
  })
  return memory
}

beforeEach(() => {
  document.body.innerHTML = ''
  mocks.fetcher.mockReset()
  setActivePinia(createPinia())
  useAuthStore().applyUser(user([home, office]))
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.restoreAllMocks()
  sessionStorage.clear()
})

describe('New workspace', () => {
  it('makes the workspace and starts over in it, in place, with a toast', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    answer({
      'POST /api/workspaces': () => Response.json(garage, { status: 201 }),
      'GET /api/auth/me': () => Response.json(user([home, office, garage])),
    })
    const memory = router()
    await memory.push('/settings/general')
    wrapper = mount(NewWorkspaceModal, {
      props: { show: true },
      attachTo: document.body,
      global: { plugins: [memory] },
    })
    await flushPromises()

    expect(button('Create and switch', dialog()).disabled).toBe(true)
    await fill(dialog().querySelector<HTMLInputElement>('input[aria-label="Name"]'), ' Garage ')
    button('Create and switch', dialog()).click()
    await flushPromises()

    const create = sent().find((request) => request.method === 'POST')
    expect(path(create!)).toBe('/api/workspaces')
    expect(await create?.json()).toEqual({ name: 'Garage' })
    expect(useAuthStore().activeWorkspaceId).toBe(garage.id)
    expect(memory.currentRoute.value.path).toBe('/')
    expect(assign).not.toHaveBeenCalled()
    expect(mocks.success).toHaveBeenCalledWith('Garage created')
  })

  it('says why a workspace was not made and stays on the dialog', async () => {
    answer({
      'POST /api/workspaces': () =>
        Response.json({ detail: 'The service is busy' }, { status: 503 }),
    })
    const memory = router()
    await memory.push('/')
    wrapper = mount(NewWorkspaceModal, {
      props: { show: true },
      attachTo: document.body,
      global: { plugins: [memory] },
    })
    await flushPromises()
    await fill(dialog().querySelector<HTMLInputElement>('input[aria-label="Name"]'), 'Garage')
    button('Create and switch', dialog()).click()
    await flushPromises()

    expect(dialog().textContent).toContain('The service is temporarily unavailable')
    expect(sent().some((request) => path(request) === '/api/auth/me')).toBe(false)
    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
  })
})

describe('a workspace’s General page', () => {
  async function open(
    answerDetail: WorkspaceDetail,
    more: Record<string, (r: Request) => Response> = {},
  ) {
    answer({
      [`GET /api/workspaces/${office.id}`]: () => Response.json(answerDetail),
      ...more,
    })
    const memory = router()
    await memory.push('/settings/general')
    // The kit's page asks Leave through the confirm host, as AppScaffold holds it.
    const host = defineComponent({
      setup: () => () => [h(WorkspaceGeneral, { id: office.id }), h(ConfirmHost)],
    })
    wrapper = mount(host, { attachTo: document.body, global: { plugins: [memory] } })
    await flushPromises()
    return memory
  }

  const removals = () => sent().filter((request) => request.method === 'DELETE')

  /** The kit's confirm question, answered; then it is gone. */
  async function answerConfirm(label: 'Cancel' | 'Leave' | 'Remove') {
    await vi.waitFor(() => dialog())
    button(label, dialog()).click()
    await vi.waitFor(() => expect(document.body.querySelector('dialog[open]')).toBeNull())
    await flushPromises()
  }

  it('shows an owner what is in it and why the only owner cannot leave', async () => {
    await open(detail())
    expect(row('In this workspace').textContent).toContain('214 things · 9 classes')
    expect(button('Export').disabled).toBe(false)
    expect(row('Leave workspace').textContent).toContain('You are the only owner')
    expect(button('Leave workspace').disabled).toBe(true)
    expect(button('Delete workspace').disabled).toBe(false)
  })

  it('lets its owner import beside the export, into this workspace, and counts what came in', async () => {
    await open(detail(), {
      'GET /api/imports': () => Response.json({ items: [] }),
    })
    const contents = row('In this workspace')
    expect(button('Import', contents).disabled).toBe(false)
    expect(button('Export', contents).disabled).toBe(false)
    button('Import', contents).click()
    await vi.waitFor(() => expect(dialog().textContent).toContain('What do you import?'))
    expect(dialog().textContent).toContain('Homebox export (.zip)')
    expect(dialog().textContent).toContain('Thinginator export (.zip)')
    expect(sent().some((request) => path(request) === '/api/imports')).toBe(true)
    // A finished import shows in the count.
    answer({
      [`GET /api/workspaces/${office.id}`]: () =>
        Response.json(detail({ contents: { ...detail().contents, things: 260 } })),
      'GET /api/imports': () => Response.json({ items: [] }),
    })
    wrapper?.findComponent({ name: 'ImportModal' }).vm.$emit('imported')
    await flushPromises()
    expect(row('In this workspace').textContent).toContain('260 things')
  })

  it('gives an editor the export without the import', async () => {
    await open(detail({ role: 'editor', leave_blocked: null, delete_blocked: 'not_owner' }))
    const contents = row('In this workspace')
    expect(button('Export', contents).disabled).toBe(false)
    expect(contents.textContent).not.toContain('Import')
    // Alone in its row, the export is the row's soft action.
    expect(look(button('Export', contents))).toBe('soft neutral')
  })

  it('puts one soft action in a row and leaving and deleting as quiet red buttons', async () => {
    await open(detail())
    const contents = row('In this workspace')
    expect(look(button('Import', contents))).toBe('soft neutral')
    expect(look(button('Export', contents))).toBe('quiet neutral')
    expect(look(button('Leave workspace'))).toBe('quiet danger')
    expect(look(button('Delete workspace'))).toBe('quiet danger')
  })

  it('sets how early a warranty ends soon and how long an ended one stays, for its owner', async () => {
    await open(detail(), {
      [`PATCH /api/workspaces/${office.id}`]: () => Response.json(office),
    })
    const soon = () =>
      row('Warranty ends soon').querySelector<HTMLInputElement>(
        'input[aria-label="Warranty ends soon, days before"]',
      )
    const ended = () =>
      row('Keep ended warranties on the dashboard').querySelector<HTMLInputElement>(
        'input[aria-label="Keep ended warranties on the dashboard, days"]',
      )
    expect([soon()?.value, ended()?.value]).toEqual(['30', '7'])
    expect(row('Warranty ends soon').textContent).toContain('days before')
    // Nothing changed: nothing to save.
    expect(row('Warranty ends soon').querySelector('button[type="submit"]')).toBeNull()

    await fill(soon(), '14')
    button('Save', row('Warranty ends soon')).click()
    await flushPromises()
    await fill(ended(), '0')
    button('Save', row('Keep ended warranties on the dashboard')).click()
    await flushPromises()

    const patches = sent().filter((request) => request.method === 'PATCH')
    expect(await Promise.all(patches.map((request) => request.json()))).toEqual([
      { warranty_soon_days: 14 },
      { warranty_ended_days: 0 },
    ])
    expect(mocks.success).toHaveBeenCalledTimes(2)
    // 0 days: an ended warranty is not shown at all, and the toast says so.
    expect(mocks.success).toHaveBeenLastCalledWith(
      'Ended warranties now leave the dashboard at once',
    )
    expect(row('Keep ended warranties on the dashboard').textContent).toContain('0 shows none')
    // Saved: the Save buttons go away again.
    expect(row('Warranty ends soon').querySelector('button[type="submit"]')).toBeNull()
  })

  it('says why a warranty window was not saved', async () => {
    await open(detail(), {
      [`PATCH /api/workspaces/${office.id}`]: () =>
        Response.json({ detail: 'Pick 0 to 365 days' }, { status: 422 }),
    })
    await fill(row('Warranty ends soon').querySelector<HTMLInputElement>('input'), '45')
    button('Save', row('Warranty ends soon')).click()
    await flushPromises()

    expect(mocks.error).toHaveBeenCalledTimes(1)
    expect(mocks.success).not.toHaveBeenCalled()
  })

  it('saves at most 365 days when Enter sends more before the field clamps it', async () => {
    await open(detail(), {
      [`PATCH /api/workspaces/${office.id}`]: () => Response.json(office),
    })
    await fill(row('Warranty ends soon').querySelector<HTMLInputElement>('input'), '400')
    // Enter in the field: the form submits without the field losing focus.
    row('Warranty ends soon')
      .querySelector('form')
      ?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await flushPromises()

    const patch = sent().find((request) => request.method === 'PATCH')
    expect(await patch?.json()).toEqual({ warranty_soon_days: 365 })
    expect(mocks.error).not.toHaveBeenCalled()
  })

  describe('the default search', () => {
    const field = () =>
      row('Default search').querySelector<HTMLInputElement>('input[aria-label="Default search"]')
    const puts = () => sent().filter((request) => request.method === 'PUT')
    const saving = (body: object, status = 200) => ({
      [`PUT /api/workspaces/${office.id}/default-search`]: () => Response.json(body, { status }),
    })

    it('an editor changes it in the search’s own field, and clears it for everything', async () => {
      await open(detail({ role: 'editor' }), saving({ default_search: 'tag:lab' }))
      expect(field()?.value).toBe('status:owned')
      expect(row('Default search').querySelector('[data-testid="query-help"]')).not.toBeNull()
      expect(row('Default search').querySelector('button[type="submit"]')).toBeNull()

      await fill(field(), ' tag:lab ')
      button('Save', row('Default search')).click()
      await flushPromises()
      expect(await Promise.all(puts().map((request) => request.json()))).toEqual([
        { default_search: 'tag:lab' },
      ])
      expect(mocks.success).toHaveBeenLastCalledWith('Default search saved')
      expect(field()?.value).toBe('tag:lab')
      expect(row('Default search').querySelector('button[type="submit"]')).toBeNull()

      answer({
        [`GET /api/workspaces/${office.id}`]: () => Response.json(detail({ role: 'editor' })),
        ...saving({ default_search: '' }),
      })
      await fill(field(), '')
      button('Save', row('Default search')).click()
      await flushPromises()
      expect(mocks.success).toHaveBeenLastCalledWith('Things now opens on everything')
    })

    it('says under the field where the server could not read it, and keeps it', async () => {
      await open(
        detail(),
        saving(
          {
            detail: {
              code: 'thing.query_invalid',
              message: 'There is no key "colour"',
              params: { start: 0, end: 6 },
            },
          },
          422,
        ),
      )
      await fill(field(), 'colour:red')
      button('Save', row('Default search')).click()
      await flushPromises()
      expect(document.body.querySelector('.t-query__problem')?.textContent).toBe(
        'There is no key "colour"',
      )
      expect(field()?.getAttribute('aria-invalid')).toBe('true')
      expect(mocks.error).not.toHaveBeenCalled()
      expect(mocks.success).not.toHaveBeenCalled()
      expect(field()?.value).toBe('colour:red')
    })

    it('a viewer reads it and is told who changes it', async () => {
      await open(detail({ role: 'viewer' }))
      expect(field()).toBeNull()
      expect(row('Default search').querySelector('code')?.textContent).toBe('status:owned')
      expect(row('Default search').textContent).toContain('owners and editors change it')
    })
  })

  describe('the default classes for new things', () => {
    const classes = {
      [`GET /api/classes`]: () =>
        Response.json({
          items: [
            { id: 'c-box', name: 'Box', fields: [] },
            { id: 'c-shelf', name: 'Shelf', fields: [] },
          ],
        }),
    }

    it('an editor picks them among the workspace’s own classes, each pick saved', async () => {
      await open(detail({ role: 'editor' }), {
        ...classes,
        [`PUT /api/workspaces/${office.id}/default-classes`]: () =>
          Response.json({ default_classes: [{ id: 'c-shelf', name: 'Shelf' }] }),
      })
      // The classes of the workspace on the page, not of the one in use.
      const read = sent().filter((request) => path(request) === '/api/classes')
      expect(read.map((request) => request.headers.get('X-Workspace-ID'))).toContain(office.id)
      const picker = wrapper
        ?.findAllComponents({ name: 'ComboBox' })
        // The one that picks several: the currency's picks one.
        .find((node) => node.props('multiple'))
      expect(picker?.props('options')).toEqual([
        { value: 'c-box', label: 'Box' },
        { value: 'c-shelf', label: 'Shelf' },
      ])
      picker?.vm.$emit('update:modelValue', ['c-shelf'])
      await flushPromises()
      const put = sent().find((request) => request.method === 'PUT')
      expect(path(put as Request)).toBe(`/api/workspaces/${office.id}/default-classes`)
      expect(await put?.json()).toEqual({ class_ids: ['c-shelf'] })
      expect(mocks.success).toHaveBeenLastCalledWith('New things start with these classes')
      expect(picker?.props('modelValue')).toEqual(['c-shelf'])
    })

    it('a viewer reads their names and is told who changes them', async () => {
      await open(detail({ role: 'viewer', default_classes: [{ id: 'c-box', name: 'Box' }] }))
      expect(row('Default classes').textContent).toContain('Box')
      expect(row('Default classes').textContent).toContain('owners and editors change them')
      expect(row('Default classes').querySelector('input')).toBeNull()
    })
  })

  // A link or the dialog's search lands on a General setting by its key, so
  // each key names exactly one row, and every setting this page adds has one.
  // Picture, Name and Leave are the kit page's own rows.
  it('gives each setting a link anchor, one row per key, none without one', async () => {
    await open(detail(), {
      'GET /api/classes': () => Response.json({ items: [] }),
    })
    const rows = [...document.body.querySelectorAll<HTMLElement>('.ik-settings-row')]
    const keyed = rows.map((one) => one.getAttribute('data-settings-anchor')).filter(Boolean)
    expect(keyed.sort()).toEqual(GENERAL_ANCHORS.map((anchor) => anchor.key).sort())
    const unkeyed = rows
      .filter((one) => !one.hasAttribute('data-settings-anchor'))
      .map((one) => spoken(one.querySelector('.ik-settings-row__label')))
    expect(unkeyed.map((label) => label.split(' ')[0])).toEqual(['Picture', 'Name', 'Leave'])
  })

  it('deletes it only once its name is typed, then starts over in the default workspace, in place', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    useAuthStore().setActiveWorkspace(office.id)
    const memory = await open(detail(), {
      [`DELETE /api/workspaces/${office.id}`]: () => Response.json({ ok: true }),
      'GET /api/auth/me': () => Response.json(user([home])),
    })
    button('Delete workspace').click()
    await flushPromises()
    const confirm = button('Delete workspace', dialog())
    expect(confirm.disabled).toBe(true)
    const typed = dialog().querySelector<HTMLInputElement>('input')
    await fill(typed, 'office')
    expect(button('Delete workspace', dialog()).disabled).toBe(true)
    await fill(typed, 'Office')
    button('Delete workspace', dialog()).click()
    await flushPromises()

    const removal = sent().find((request) => request.method === 'DELETE')
    expect(path(removal!)).toBe(`/api/workspaces/${office.id}`)
    expect(await removal?.json()).toEqual({ confirm_name: 'Office' })
    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
    expect(memory.currentRoute.value.path).toBe('/')
    expect(assign).not.toHaveBeenCalled()
    expect(mocks.success).toHaveBeenCalledWith('Office deleted')
  })

  it('deleted, but the account could not be read again: it still starts over in another workspace', async () => {
    useAuthStore().setActiveWorkspace(office.id)
    const memory = await open(detail(), {
      [`DELETE /api/workspaces/${office.id}`]: () => Response.json({ ok: true }),
      'GET /api/auth/me': () => Response.json({ detail: 'Down' }, { status: 503 }),
    })
    button('Delete workspace').click()
    await flushPromises()
    await fill(dialog().querySelector<HTMLInputElement>('input'), 'Office')
    button('Delete workspace', dialog()).click()
    await flushPromises()

    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
    expect(memory.currentRoute.value.path).toBe('/')
  })

  it('leaves only once the member says so, then starts over in the default workspace, in place', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    useAuthStore().setActiveWorkspace(office.id)
    const memory = await open(detail({ leave_blocked: null }), {
      [`DELETE /api/workspaces/${office.id}/members/019f71aa-0000-7000-8000-000000000001`]: () =>
        Response.json({ ok: true }),
      'GET /api/auth/me': () => Response.json(user([home])),
    })
    button('Leave workspace').click()
    await answerConfirm('Cancel')
    expect(removals()).toEqual([])

    button('Leave workspace').click()
    await answerConfirm('Leave')
    expect(removals().map(path)).toEqual([
      `/api/workspaces/${office.id}/members/019f71aa-0000-7000-8000-000000000001`,
    ])
    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
    expect(memory.currentRoute.value.path).toBe('/')
    expect(assign).not.toHaveBeenCalled()
  })

  it('warns before leaving that the API tokens acting in it stop working', async () => {
    await open(detail({ leave_blocked: null }))
    button('Leave workspace').click()
    await vi.waitFor(() => dialog())

    const question = dialog().textContent?.replace(/\s+/g, ' ') ?? ''
    expect(question).toContain(`Leave ${office.name}?`)
    expect(question).toContain(
      `You lose access until an owner invites you again. API tokens that act in ${office.name} stop working.`,
    )
    await answerConfirm('Cancel')
    expect(removals()).toEqual([])
  })

  describe('its picture', () => {
    const picture = `/api/workspaces/${office.id}/avatar/abcdef0123456789`
    const pictureRoutes = (after: string | null, role = 'owner') => ({
      [`GET ${picture}`]: () => new Response(new Blob(['webp'], { type: 'image/webp' })),
      [`PUT /api/workspaces/${office.id}/avatar`]: () => Response.json({ avatar: picture }),
      [`DELETE /api/workspaces/${office.id}/avatar`]: () => new Response(null, { status: 204 }),
      'GET /api/auth/me': () => Response.json(user([home, { ...office, role, avatar: after }])),
    })
    const pictureRequests = () =>
      sent().filter((request) => path(request) === `/api/workspaces/${office.id}/avatar`)

    beforeEach(() => {
      vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:picture')
      vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    })

    it('lets its owner upload one, cropped in a rounded square, to this workspace', async () => {
      await open(detail(), pictureRoutes(picture))
      expect(row('Picture').querySelector('.ik-avatar--rounded')?.textContent).toBe('OF')
      const input = row('Picture').querySelector<HTMLInputElement>('input[type="file"]')
      const file = new File([new Uint8Array(2048)], 'logo.jpg', { type: 'image/jpeg' })
      Object.defineProperty(input, 'files', { value: [file], configurable: true })
      input?.dispatchEvent(new Event('change'))
      await flushPromises()
      const image = dialog().querySelector('img')
      Object.defineProperty(image, 'naturalWidth', { value: 300 })
      Object.defineProperty(image, 'naturalHeight', { value: 200 })
      image?.dispatchEvent(new Event('load'))
      await flushPromises()
      expect(dialog().querySelector('.ik-avatar-crop--workspace')).toBeInstanceOf(HTMLElement)
      button('Save picture', dialog()).click()
      await vi.waitFor(() => expect(mocks.success).toHaveBeenCalledWith('Picture saved'))
      expect(pictureRequests().map((request) => request.method)).toEqual(['PUT'])
      // The switcher and the block read it from /auth/me again.
      expect(sent().some((request) => path(request) === '/api/auth/me')).toBe(true)
    })

    it('lets an editor remove it', async () => {
      useAuthStore().applyUser(user([home, { ...office, role: 'editor', avatar: picture }]))
      await open(detail({ role: 'editor' }), pictureRoutes(null, 'editor'))
      await vi.waitFor(() =>
        expect(row('Picture').querySelector('.ik-avatar img')).toBeInstanceOf(HTMLImageElement),
      )
      button('Remove', row('Picture')).click()
      // The kit asks first; nothing is sent until the answer.
      await vi.waitFor(() =>
        expect(dialog().textContent).toContain('Remove the workspace’s avatar?'),
      )
      expect(pictureRequests()).toEqual([])
      await answerConfirm('Remove')
      await vi.waitFor(() => expect(mocks.success).toHaveBeenCalledWith('Picture removed'))
      expect(pictureRequests().map((request) => request.method)).toEqual(['DELETE'])
    })

    it('removes the picture of the workspace on show after the page moves to another', async () => {
      const homePicture = `/api/workspaces/${home.id}/avatar/0123456789abcdef`
      useAuthStore().applyUser(
        user([
          { ...home, avatar: homePicture },
          { ...office, avatar: picture },
        ]),
      )
      answer({
        [`GET /api/workspaces/${office.id}`]: () => Response.json(detail()),
        [`GET /api/workspaces/${home.id}`]: () =>
          Response.json(detail({ id: home.id, name: 'Home', kind: 'personal' })),
        [`DELETE /api/workspaces/${home.id}/avatar`]: () => new Response(null, { status: 204 }),
        'GET /api/auth/me': () => Response.json(user([home, office])),
      })
      const shown = ref(office.id)
      const host = defineComponent({
        setup: () => () => [h(WorkspaceGeneral, { id: shown.value }), h(ConfirmHost)],
      })
      const memory = router()
      await memory.push('/settings/general')
      wrapper = mount(host, { attachTo: document.body, global: { plugins: [memory] } })
      await flushPromises()
      shown.value = home.id
      await vi.waitFor(() => expect(row('Picture').textContent).toContain('Picture'))
      await vi.waitFor(() => expect(document.body.textContent).toContain('How Home is set up'))
      button('Remove', row('Picture')).click()
      await answerConfirm('Remove')
      await vi.waitFor(() => expect(mocks.success).toHaveBeenCalledWith('Picture removed'))
      expect(
        sent()
          .filter((request) => request.method === 'DELETE')
          .map(path),
      ).toEqual([`/api/workspaces/${home.id}/avatar`])
    })

    it('shows a viewer the picture with no way to change it, and why', async () => {
      useAuthStore().applyUser(user([home, { ...office, role: 'viewer', avatar: picture }]))
      await open(
        detail({ role: 'viewer', leave_blocked: null, delete_blocked: 'not_owner' }),
        pictureRoutes(picture, 'viewer'),
      )
      await vi.waitFor(() =>
        expect(row('Picture').querySelector('.ik-avatar img')).toBeInstanceOf(HTMLImageElement),
      )
      expect(row('Picture').textContent).toContain('The workspace’s owners and editors change it.')
      expect(row('Picture').querySelector('button, input[type="file"]')).toBeNull()
    })
  })

  it('shows a viewer the workspace without the owner’s controls', async () => {
    await open(
      detail({
        role: 'viewer',
        leave_blocked: null,
        delete_blocked: 'not_owner',
        members: detail().members.map((one) => ({ ...one, you: !one.you })),
      }),
    )
    // The warranty windows read as words, with no field to change them.
    expect(row('Warranty ends soon').querySelector('input')).toBeNull()
    expect(row('Warranty ends soon').textContent).toContain('30 days before')
    expect(row('Keep ended warranties on the dashboard').querySelector('input')).toBeNull()
    expect(row('Keep ended warranties on the dashboard').textContent).toContain('7 days')
    expect(row('Default currency').textContent).toContain('The workspace’s owners change it.')
    expect(row('Delete workspace').textContent).toContain('Only its owners can delete it.')
    expect(button('Delete workspace').disabled).toBe(true)
    expect(button('Leave workspace').disabled).toBe(false)
    // A viewer exports and imports nothing.
    expect(document.body.textContent).not.toContain('Export')
    expect(row('In this workspace').textContent).not.toContain('Import')
  })

  it('opens the label templates on the Labels page’s Templates, where they are written', async () => {
    useAuthStore().setActiveWorkspace(office.id)
    const memory = await open(detail())
    expect(button('Open in Labels').disabled).toBe(false)
    button('Open in Labels').click()
    await flushPromises()
    expect(memory.currentRoute.value.path).toBe('/labels')
    expect(memory.currentRoute.value.query.tab).toBe('templates')
  })

  it('frames its settings under their own headings: the workspace’s, Warranties, Search, New things, Labels, Contents, then the danger zone', async () => {
    await open(detail())
    const groups = [...document.body.querySelectorAll('.ik-settings-group')].map((group) => ({
      title: group.querySelector('.ik-settings-group__title')?.textContent?.trim(),
      rows: [...group.querySelectorAll('.ik-settings-row__label')].map((label) =>
        label.textContent?.trim(),
      ),
    }))
    expect(groups).toEqual([
      { title: 'Office', rows: ['Picture', 'Name', 'Default currency'] },
      {
        title: 'Warranties',
        rows: ['Warranty ends soon', 'Keep ended warranties on the dashboard'],
      },
      { title: 'Search', rows: ['Default search'] },
      { title: 'New things', rows: ['Default classes'] },
      { title: 'Labels', rows: ['Label templates'] },
      { title: 'Contents', rows: ['In this workspace'] },
      { title: expect.any(String), rows: ['Leave workspace', 'Delete workspace'] },
    ])
  })
})

describe('the Settings search', () => {
  // The nav's sections the search finds, and under General the settings it
  // finds by name, each a link to its row (`/settings/general#…`).
  const sections = () =>
    [...document.body.querySelectorAll('dialog[open] nav [data-section]:not([data-anchor])')].map(
      (one) => one.textContent?.trim() ?? '',
    )
  const settingLinks = () =>
    [...document.body.querySelectorAll<HTMLAnchorElement>('dialog[open] nav a[data-anchor]')].map(
      (one) => [one.textContent?.trim() ?? '', one.getAttribute('href')],
    )

  for (const [query, found] of [
    ['currency', [['Default currency', '/settings/general#default-currency']]],
    [
      'warranty',
      [
        ['Warranty ends soon', '/settings/general#warranty-soon'],
        ['Keep ended warranties on the dashboard', '/settings/general#warranty-ended'],
      ],
    ],
    [
      'warranties',
      [
        ['Warranty ends soon', '/settings/general#warranty-soon'],
        ['Keep ended warranties on the dashboard', '/settings/general#warranty-ended'],
      ],
    ],
    ['default search', [['Default search', '/settings/general#default-search']]],
    ['default classes', [['Default classes', '/settings/general#default-classes']]],
    ['new things', [['Default classes', '/settings/general#default-classes']]],
    ['contents', [['Contents', '/settings/general#contents']]],
    ['import', [['Contents', '/settings/general#contents']]],
  ] as const) {
    it(`finds the workspace’s General page by “${query}”, and the setting under it`, async () => {
      answer({ [`GET /api/workspaces/${office.id}`]: () => Response.json(detail()) })
      ;({ wrapper } = await openSettings('/settings/account'))
      const input = document.body.querySelector<HTMLInputElement>(
        'dialog[open] input[type="search"], dialog[open] input[aria-label="Search settings"]',
      )
      await fill(input, query)
      expect(sections()).toEqual(['General'])
      expect(settingLinks()).toEqual(found)
    })
  }
})

describe('a workspace’s member invites', () => {
  const pending = {
    id: '019f71aa-0000-7000-8000-0000000000c1',
    role: 'viewer',
    note: 'for sam',
    created_at: '2026-11-13T10:00:00Z',
    expires_at: '2026-11-20T10:00:00Z',
    created_by: 'jordan',
  }

  async function open(more: Record<string, (r: Request) => Response> = {}) {
    answer({
      [`GET /api/workspaces/${office.id}`]: () => Response.json(detail({ invites: [pending] })),
      ...more,
    })
    const memory = router()
    await memory.push('/settings/member-invites')
    // Revoke asks through the confirm host, as AppScaffold holds it.
    const host = defineComponent({
      setup: () => () => [h(MemberInvites, { id: office.id, name: 'Office' }), h(ConfirmHost)],
    })
    wrapper = mount(host, { attachTo: document.body, global: { plugins: [memory] } })
    await flushPromises()
  }

  it('makes an invite link an owner can copy', async () => {
    await open({
      [`POST /api/workspaces/${office.id}/invites`]: () =>
        Response.json(
          { ...pending, role: 'editor', note: null, code: 'code-123' },
          { status: 201 },
        ),
    })
    button('+ Invite member').click()
    await flushPromises()
    button('Create link', dialog()).click()
    await flushPromises()

    const create = sent().find((request) => request.method === 'POST')
    expect(await create?.json()).toEqual({ role: 'editor', expires_in_days: 7, note: null })
    const link = dialog().querySelector<HTMLInputElement>('input[aria-label="Invite link"]')
    expect(link?.value).toBe(`${window.location.origin}/join/code-123`)
    // As the kit's own invite reveal: Done is the dialog's one primary, Copy link soft.
    const primaries = [...dialog().querySelectorAll<HTMLElement>('.ik-button--primary')].filter(
      (one) => !one.closest('.ik-confirm'),
    )
    expect(primaries.map((one) => one.textContent?.trim())).toEqual(['Done'])
    expect(look(button('Copy link', dialog()))).toBe('soft neutral')
  })

  it('shows each pending invite as an invite: an envelope, no letter, no avatar, and Pending said once by the group', async () => {
    await open()
    const invite = row('for sam')
    expect(invite.querySelector('.ik-avatar')).toBeNull()
    const mark = invite.querySelector('.ik-account-identity')?.firstElementChild
    expect(mark?.getAttribute('aria-hidden')).toBe('true')
    expect(mark?.querySelector('svg')).not.toBeNull()
    // A letter there read as somebody's initial.
    expect(mark?.textContent?.trim()).toBe('')
    // The group is titled Pending; each row saying it again was noise.
    expect(invite.textContent).not.toContain('Pending')
    expect(spoken(invite.querySelector('.ik-settings-row__label'))).toBe('for sam')
    const group = invite.closest('.ik-settings-group')
    expect(group?.textContent).toContain('Pending')
  })

  it('lists the pending invites and revokes one', async () => {
    await open({
      [`DELETE /api/workspaces/${office.id}/invites/${pending.id}`]: () =>
        Response.json({ ok: true }),
    })
    expect(row('for sam').textContent).toContain('viewer')
    const revoke = button('Revoke', row('for sam'))
    expect(look(revoke)).toBe('quiet danger')
    const deletes = () =>
      sent()
        .filter((request) => request.method === 'DELETE')
        .map(path)

    // A revoked link cannot be brought back, so it asks first.
    revoke.click()
    await vi.waitFor(() => expect(dialog().textContent).toContain('Revoke this invite?'))
    button('Cancel', dialog()).click()
    await vi.waitFor(() => expect(document.body.querySelector('dialog[open]')).toBeNull())
    await flushPromises()
    expect(deletes()).toEqual([])

    button('Revoke', row('for sam')).click()
    await vi.waitFor(() => dialog())
    button('Revoke invite', dialog()).click()
    await flushPromises()
    await vi.waitFor(() =>
      expect(deletes()).toEqual([`/api/workspaces/${office.id}/invites/${pending.id}`]),
    )
    expect(mocks.success).toHaveBeenCalledWith('Invite revoked')
  })
})
