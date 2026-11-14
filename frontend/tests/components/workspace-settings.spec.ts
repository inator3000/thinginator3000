// Settings → Workspaces: a new workspace, and one workspace's screen as its
// owner and as a viewer sees it. The real API client runs; only the network
// under it is replaced, so the tests see the requests the app sends.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher, success: vi.fn(), error: vi.fn(), warning: vi.fn() }
})

vi.mock('@inator/ui-kit/v2', async (original) => ({
  ...(await original<typeof import('@inator/ui-kit/v2')>()),
  useToast: () => ({ success: mocks.success, error: mocks.error, warning: mocks.warning }),
}))

import { ConfirmHost } from '@inator/ui-kit/v2'
import { setTokensFromResponse, type User, type WorkspaceDetail } from '../../src/api/client'
import NewWorkspaceModal from '../../src/components/NewWorkspaceModal.vue'
import { useAuthStore } from '../../src/stores/auth'
import WorkspaceScreen from '../../src/views/settings/WorkspaceScreen.vue'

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
    username: 'misaka',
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
    created_at: '2026-10-01T10:00:00Z',
    contents: { things: 214, places: 12, classes: 9, photos: 30, documents: 2, file_bytes: 0 },
    members: [
      {
        user_id: '019f71aa-0000-7000-8000-000000000001',
        username: 'misaka',
        role: 'owner',
        joined_at: '2026-10-01T10:00:00Z',
        you: true,
        personal_owner: false,
      },
      {
        user_id: '019f71aa-0000-7000-8000-000000000002',
        username: 'asuka',
        role: 'editor',
        joined_at: '2026-10-02T10:00:00Z',
        you: false,
        personal_owner: false,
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

function row(label: string): HTMLElement {
  const found = [...document.body.querySelectorAll<HTMLElement>('.ik-settings-row')].find((one) =>
    one.querySelector('.ik-settings-row__label')?.textContent?.trim().startsWith(label),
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
  it('makes the workspace and starts over in it', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    answer({
      'POST /api/workspaces': () => Response.json(garage, { status: 201 }),
      'GET /api/auth/me': () => Response.json(user([home, office, garage])),
    })
    const memory = router()
    await memory.push('/settings/workspaces')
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
    expect(assign).toHaveBeenCalledWith('/')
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

describe('a workspace’s screen', () => {
  async function open(
    answerDetail: WorkspaceDetail,
    more: Record<string, (r: Request) => Response> = {},
  ) {
    answer({
      [`GET /api/workspaces/${office.id}`]: () => Response.json(answerDetail),
      ...more,
    })
    const memory = router()
    await memory.push(`/settings/workspaces/${office.id}`)
    // The screen asks Remove and Leave through the kit's confirm host, as AppScaffold holds it.
    const host = defineComponent({
      setup: () => () => [h(WorkspaceScreen, { id: office.id }), h(ConfirmHost)],
    })
    wrapper = mount(host, { attachTo: document.body, global: { plugins: [memory] } })
    await flushPromises()
    return memory
  }

  const removals = () => sent().filter((request) => request.method === 'DELETE')

  /** The kit's confirm question, answered; then it is gone. */
  async function answerConfirm(label: 'Cancel' | 'Remove' | 'Leave') {
    await vi.waitFor(() => dialog())
    button(label, dialog()).click()
    await vi.waitFor(() => expect(document.body.querySelector('dialog[open]')).toBeNull())
    await flushPromises()
  }

  it('shows an owner what is in it, its members, and why the only owner cannot leave', async () => {
    await open(
      detail({
        members: [
          ...detail().members,
          {
            user_id: '019f71aa-0000-7000-8000-000000000003',
            username: 'rei',
            role: 'owner',
            joined_at: '2026-10-03T10:00:00Z',
            you: false,
            personal_owner: true,
          },
        ],
      }),
    )
    expect(row('Contents').textContent).toContain('214 things · 12 places · 9 classes')
    expect(row('asuka').querySelector('select, [role="combobox"]')).not.toBeNull()
    expect(row('misaka').textContent).toContain('(you)')
    // Their own role and the personal owner's are not theirs to change here.
    expect(row('misaka').querySelector('select, [role="combobox"]')).toBeNull()
    expect(row('misaka').querySelector('button[aria-label^="Remove"]')).toBeNull()
    expect(row('rei').querySelector('select, [role="combobox"]')).toBeNull()
    expect(row('rei').querySelector('button[aria-label^="Remove"]')).toBeNull()
    expect(row('asuka').querySelector('button[aria-label="Remove asuka"]')).not.toBeNull()
    expect(row('Leave workspace').textContent).toContain('You are the only owner')
    expect(button('Leave').disabled).toBe(true)
    expect(button('Delete').disabled).toBe(false)
    expect(button('Invite member')).toBeTruthy()
  })

  it('renames it for its owner', async () => {
    await open(detail(), {
      [`PATCH /api/workspaces/${office.id}`]: () => Response.json({ ...office, name: 'Workshop' }),
      'GET /api/auth/me': () => Response.json(user([home, { ...office, name: 'Workshop' }])),
    })
    await fill(document.body.querySelector<HTMLInputElement>('#t-workspace-name'), 'Workshop')
    button('Save').click()
    await flushPromises()

    const patch = sent().find((request) => request.method === 'PATCH')
    expect(await patch?.json()).toEqual({ name: 'Workshop' })
    expect(wrapper?.findComponent(WorkspaceScreen).emitted('named')?.at(-1)).toEqual(['Workshop'])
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

  it('deletes it only once its name is typed, and sends the name typed', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    const memory = await open(detail(), {
      [`DELETE /api/workspaces/${office.id}`]: () => Response.json({ ok: true }),
      'GET /api/auth/me': () => Response.json(user([home])),
    })
    button('Delete').click()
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
    // Office was not the active workspace: the list again, no new start.
    expect(memory.currentRoute.value.path).toBe('/settings/workspaces')
    expect(assign).not.toHaveBeenCalled()
  })

  it('makes an invite link an owner can copy', async () => {
    await open(detail(), {
      [`POST /api/workspaces/${office.id}/invites`]: () =>
        Response.json(
          {
            id: '019f71aa-0000-7000-8000-0000000000c1',
            role: 'editor',
            note: null,
            created_at: '2026-11-13T10:00:00Z',
            expires_at: '2026-11-20T10:00:00Z',
            created_by: 'misaka',
            code: 'code-123',
          },
          { status: 201 },
        ),
    })
    button('Invite member').click()
    await flushPromises()
    button('Create link', dialog()).click()
    await flushPromises()

    const create = sent().find((request) => request.method === 'POST')
    expect(await create?.json()).toEqual({ role: 'editor', expires_in_days: 7, note: null })
    const link = dialog().querySelector<HTMLInputElement>('input[aria-label="Invite link"]')
    expect(link?.value).toBe(`${window.location.origin}/join/code-123`)
  })

  it('removes a member only once the owner says so', async () => {
    await open(detail(), {
      [`DELETE /api/workspaces/${office.id}/members/019f71aa-0000-7000-8000-000000000002`]: () =>
        Response.json({ ok: true }),
    })
    document.body.querySelector<HTMLElement>('button[aria-label="Remove asuka"]')?.click()
    await vi.waitFor(() => expect(dialog().textContent).toContain('Remove asuka?'))
    await answerConfirm('Cancel')
    expect(removals()).toEqual([])

    document.body.querySelector<HTMLElement>('button[aria-label="Remove asuka"]')?.click()
    await answerConfirm('Remove')
    expect(removals().map(path)).toEqual([
      `/api/workspaces/${office.id}/members/019f71aa-0000-7000-8000-000000000002`,
    ])
  })

  it('leaves only once the member says so, then starts over in the default workspace', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    useAuthStore().setActiveWorkspace(office.id)
    const memory = await open(detail({ leave_blocked: null }), {
      [`DELETE /api/workspaces/${office.id}/members/019f71aa-0000-7000-8000-000000000001`]: () =>
        Response.json({ ok: true }),
      'GET /api/auth/me': () => Response.json(user([home])),
    })
    button('Leave').click()
    await answerConfirm('Cancel')
    expect(removals()).toEqual([])

    button('Leave').click()
    await answerConfirm('Leave')
    expect(removals().map(path)).toEqual([
      `/api/workspaces/${office.id}/members/019f71aa-0000-7000-8000-000000000001`,
    ])
    // Office was the active workspace: the app starts over in the default one.
    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
    expect(memory.currentRoute.value.path).toBe('/')
    expect(assign).toHaveBeenCalledWith('/')
  })

  it('starts over in the default workspace once the active one is deleted', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    useAuthStore().setActiveWorkspace(office.id)
    await open(detail(), {
      [`DELETE /api/workspaces/${office.id}`]: () => Response.json({ ok: true }),
      'GET /api/auth/me': () => Response.json(user([home])),
    })
    button('Delete').click()
    await flushPromises()
    await fill(dialog().querySelector<HTMLInputElement>('input'), 'Office')
    button('Delete workspace', dialog()).click()
    await flushPromises()

    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
    expect(assign).toHaveBeenCalledWith('/')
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
    expect(document.body.querySelector('#t-workspace-name')).toBeNull()
    // The warranty windows read as words, with no field to change them.
    expect(row('Warranty ends soon').querySelector('input')).toBeNull()
    expect(row('Warranty ends soon').textContent).toContain('30 days before')
    expect(row('Keep ended warranties on the dashboard').querySelector('input')).toBeNull()
    expect(row('Keep ended warranties on the dashboard').textContent).toContain('7 days')
    expect(document.body.textContent).not.toContain('Invite member')
    expect(row('misaka').querySelector('select, [role="combobox"]')).toBeNull()
    expect(row('Delete workspace').textContent).toContain('Only its owners can delete it.')
    expect(button('Delete').disabled).toBe(true)
    expect(button('Leave').disabled).toBe(false)
    // A viewer exports nothing.
    expect(document.body.textContent).not.toContain('Export')
  })
})
