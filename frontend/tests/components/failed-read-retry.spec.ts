// Every read a page makes that fails says so in the same notice, with Try
// again: the reader goes on without reloading the app. The pages run on the
// app's own router; only the network under it is replaced, and one read of
// each page fails once.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, type Pinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { type Component, h } from 'vue'
import { RouterView } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher, noEditor: 0 }
})
// The text editor's own code is a read too: it fails as often as `noEditor` says.
vi.mock('../../src/lib/dataFormat', async (original) => {
  const real = await original<typeof import('../../src/lib/dataFormat')>()
  return {
    loadDataFormat: async () => {
      if (mocks.noEditor > 0) {
        mocks.noEditor -= 1
        throw new TypeError('Failed to fetch dynamically imported module')
      }
      return real.loadDataFormat()
    },
  }
})

import { setTokensFromResponse } from '../../src/api/client'
import AddClassModal from '../../src/components/AddClassModal.vue'
import AddToListModal from '../../src/components/AddToListModal.vue'
import BulkEditModal from '../../src/components/BulkEditModal.vue'
import ClassImportDialog from '../../src/components/ClassImportDialog.vue'
import DashboardCardDialog from '../../src/components/dashboard/DashboardCardDialog.vue'
import DashboardChartDialog from '../../src/components/dashboard/DashboardChartDialog.vue'
import DashboardGroupDialog from '../../src/components/dashboard/DashboardGroupDialog.vue'
import DashboardImportDialog from '../../src/components/dashboard/DashboardImportDialog.vue'
import DashboardJsonDialog from '../../src/components/dashboard/DashboardJsonDialog.vue'
import FillSlotModal from '../../src/components/FillSlotModal.vue'
import ImportFlow from '../../src/components/ImportFlow.vue'
import LabelTemplatesPanel from '../../src/components/LabelTemplatesPanel.vue'
import PickClassModal from '../../src/components/PickClassModal.vue'
import PickListModal from '../../src/components/PickListModal.vue'
import PlacePicker from '../../src/components/PlacePicker.vue'
import ShareListModal from '../../src/components/ShareListModal.vue'
import ThingFormPhotos from '../../src/components/ThingFormPhotos.vue'
import { router } from '../../src/router'
import { useAuthStore } from '../../src/stores/auth'
import WorkspaceMembers from '../../src/views/settings/WorkspaceMembers.vue'
import { cardsBody, dashboardsBody } from './dashboard-support'
import { LAMP, thing } from './thing-page-support'

const HOME = '019f71aa-0000-7000-8000-0000000000a1'
const LIST = '019f71aa-0000-7000-8000-0000000000b1'
const CLASS = '019f71aa-0000-7000-8000-0000000000c1'
const EMPTY = { items: [], next_cursor: null, has_more: false, total: 0 }
const list = {
  id: LIST,
  name: 'To sell',
  kind: 'static',
  description: null,
  q: '',
  status: [],
  tag: [],
  place_id: null,
  view: 'rows',
  columns: [],
  pins: [],
  sort: 'manual',
  direction: 'asc',
  item_count: 0,
  shared: false,
  reservations: 'off',
}
const cls = {
  id: CLASS,
  name: 'Machine',
  description: null,
  fields: [],
  own_fields: [],
  parent_id: null,
  counted: false,
  name_template: null,
  things_count: 0,
}

/** What each read answers with, by the end of its path. */
const ANSWERS: [RegExp, unknown][] = [
  [
    /\/auth\/me$/,
    {
      id: '019f71aa-0000-7000-8000-000000000001',
      username: 'jordan',
      email: null,
      avatar_url: null,
      locale: 'en',
      is_admin: false,
      workspaces: [{ id: HOME, name: 'Home', kind: 'personal', role: 'owner' }],
      default_workspace_id: HOME,
    },
  ],
  [new RegExp(`/things/${LAMP}$`), thing()],
  [/\/photos$/, { items: [], limit: 20 }],
  [/\/documents$/, { items: [], limit: 20 }],
  [new RegExp(`/things/${LAMP}/maintenance$`), { items: [], series: [], spent: [] }],
  [new RegExp(`/lists/${LIST}$`), list],
  [new RegExp(`/classes/${CLASS}$`), cls],
  [
    /\/classes\/builtin$/,
    {
      items: [
        {
          key: 'details',
          name: 'Details',
          fields: [],
          custom_fields: [],
          hidden: [],
          order: [],
          things_count: 0,
        },
      ],
    },
  ],
  [/\/dashboards$/, dashboardsBody()],
  [/\/dashboards\/home\/cards$/, cardsBody([])],
  [
    /\/dashboard$/,
    {
      things: 0,
      status_counts: { owned: 0, wanted: 0, gone: 0 },
      places: 0,
      top_level_places: 0,
      added_last_7_days: 0,
      recently_added: [],
      needs_attention_count: 0,
      needs_attention: [],
      classes: [],
      paid_by_currency: [],
      maintenance_due: [],
      maintenance_due_count: 0,
      maintenance_overdue_count: 0,
      warranties_ending: [],
    },
  ],
  [/\/things\/tags$/, []],
  [/\/candidates$/, { accepted: [], accepts_classes: [], inside: [], others: [] }],
  [/\/label-templates$/, { items: [], defaults: {} }],
  [
    new RegExp(`/workspaces/${HOME}$`),
    {
      id: HOME,
      name: 'Home',
      members: [
        {
          user_id: 'u1',
          username: 'jordan',
          role: 'owner',
          joined_at: '2026-10-19T10:00:00Z',
          last_seen: null,
          avatar: null,
          you: true,
          can_remove: false,
          can_change_role: false,
          reasons: {},
        },
      ],
    },
  ],
]

let pinia: Pinia
let wrapper: ReturnType<typeof mount> | undefined
/** The read that fails, and how many times it was asked. */
let failing: { path: RegExp; times: number; asked: number }

beforeEach(async () => {
  sessionStorage.clear()
  localStorage.clear()
  pinia = createPinia()
  setActivePinia(pinia)
  failing = { path: /^$/, times: 0, asked: 0 }
  mocks.fetcher.mockReset()
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    const path = new URL(request.url).pathname
    if (failing.path.test(path)) {
      failing.asked += 1
      if (failing.asked <= failing.times)
        return Response.json({ detail: 'Unavailable' }, { status: 503 })
    }
    const answer = ANSWERS.find(([one]) => one.test(path))
    return Response.json(answer ? answer[1] : EMPTY)
  })
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  await router.push('/tags')
  await useAuthStore().bootstrap()
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const settled = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 50))
  await flushPromises()
}
const retries = () =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].filter(
    (one) => one.textContent?.trim() === 'Try again',
  )

async function failsOnce(path: RegExp, open: () => Promise<unknown>) {
  failing = { path, times: 1, asked: 0 }
  await open()
  await settled()
  expect(failing.asked, 'it was read once').toBe(1)
  expect(document.body.textContent).toMatch(/temporarily unavailable|could not be/)
  expect(retries(), 'the notice offers Try again').toHaveLength(1)
  retries()[0]?.click()
  await settled()
  expect(failing.asked, 'and it was read again').toBe(2)
  expect(retries(), 'the notice is gone').toHaveLength(0)
}

const PAGES: [string, string, RegExp][] = [
  ["the dashboard's numbers", '/', /\/dashboard$/],
  ['a Thing', `/things/${LAMP}`, new RegExp(`/things/${LAMP}$`)],
  ['its photos', `/things/${LAMP}`, /\/photos$/],
  ['its documents', `/things/${LAMP}`, /\/documents$/],
  ['its maintenance', `/things/${LAMP}`, new RegExp(`/things/${LAMP}/maintenance$`)],
  ['its history', `/things/${LAMP}`, /\/events$/],
  ['a list', `/lists/${LIST}`, new RegExp(`/lists/${LIST}$`)],
  ["a list's things", `/lists/${LIST}`, new RegExp(`/lists/${LIST}/items$`)],
  ['a class', `/classes/${CLASS}`, new RegExp(`/classes/${CLASS}$`)],
  ['a built-in class', '/classes/built-in/details', /\/classes\/builtin$/],
]
it.each(PAGES)(
  '%s: a failed read offers Try again, which reads it again',
  async (_, path, read) => {
    await failsOnce(read, async () => {
      await router.push(path)
      wrapper = mount(
        { render: () => h(RouterView) },
        { global: { plugins: [router, pinia] }, attachTo: document.body },
      )
    })
  },
)

const part = (component: Component, props: Record<string, unknown>) => async () => {
  wrapper = mount(component, {
    props,
    global: { plugins: [router, pinia] },
    attachTo: document.body,
  })
}
it("the Thing form's photos that could not be read are read again", async () => {
  const props = { thingId: LAMP, thingName: 'Lamp', files: [], removed: [], order: [] }
  await failsOnce(/\/photos$/, part(ThingFormPhotos, props))
})
it("the workspace's own label templates that could not be read are read again", async () => {
  await failsOnce(/\/label-templates$/, part(LabelTemplatesPanel, {}))
})
it('the members that could not be read are read again, with no empty list meanwhile', async () => {
  const path = new RegExp(`/workspaces/${HOME}$`)
  await failsOnce(path, async () => {
    await part(WorkspaceMembers, { id: HOME, name: 'Home', owner: true })()
    await settled()
    expect(document.body.textContent).not.toContain('No members')
  })
  expect(document.body.textContent).toContain('jordan')
})

const field = {
  id: 'f1',
  name: 'CPU',
  type: 'item',
  slot: { count: 1, accepts: [], children: [], allowed_children: null },
}
const dashboardId = 'home'
const DIALOGS: [string, RegExp, Component, Record<string, unknown>][] = [
  ['Move', /\/places\/tree$/, PlacePicker, { open: true, current: null }],
  ['Add a class', /\/classes$/, AddClassModal, { thing: thing() }],
  ['Add to list', /\/lists$/, AddToListModal, { thing: thing(), lists: [] }],
  ['Fill a slot', /\/candidates$/, FillSlotModal, { thing: thing(), field, className: 'Server' }],
  ['Share a list', /\/share$/, ShareListModal, { list }],
  ['Add a class to several', /\/classes$/, PickClassModal, { count: 2, busy: false, failure: '' }],
  ['Add several to a list', /\/lists$/, PickListModal, { count: 2, busy: false, failure: '' }],
  ['Edit several', /bulk-edit$/, BulkEditModal, { count: 1, ids: [LAMP] }],
  ['Import', /\/imports$/, ImportFlow, {}],
  ['a search card', /\/lists$/, DashboardCardDialog, { dashboardId }],
  ['a group card', /\/lists$/, DashboardGroupDialog, { dashboardId }],
  ['a chart card', /\/lists$/, DashboardChartDialog, { dashboardId }],
  [
    'a page as text',
    /\/dashboards\/home\/definition/,
    DashboardJsonDialog,
    { page: dashboardsBody().dashboards[0], canAddShared: true },
  ],
]
it.each(DIALOGS)('%s: the dialog offers Try again too', async (_, path, dialog, props) => {
  await failsOnce(path, async () => {
    await part(dialog, { show: false, ...props })()
    await wrapper?.setProps({ show: true })
  })
})

it.each([
  ['importing classes', ClassImportDialog, {}],
  ['importing dashboard pages', DashboardImportDialog, { canAddShared: true }],
  ['label templates', LabelTemplatesPanel, { canEdit: true }],
])('%s: an editor that did not load is loaded again', async (_, dialog, props) => {
  mocks.noEditor = 1
  await part(dialog, { show: true, ...props })()
  await settled()
  expect(retries()).toHaveLength(1)
  retries()[0]?.click()
  await settled()
  expect(retries()).toHaveLength(0)
  expect(mocks.noEditor).toBe(0)
})

it.each([
  ['search', DashboardCardDialog],
  ['group', DashboardGroupDialog],
  ['chart', DashboardChartDialog],
])('Try again in a %s card’s dialog keeps what was typed', async (_, dialog) => {
  failing = { path: /\/lists$/, times: 1, asked: 0 }
  // Found anew each time: the form is drawn again once it has loaded.
  const title = () => {
    const found = [...document.querySelectorAll<HTMLInputElement>('dialog input')].find((one) =>
      /title/i.test(one.getAttribute('aria-label') ?? one.closest('label')?.textContent ?? ''),
    )
    if (!found) throw new Error('no title field')
    return found
  }
  await part(dialog, { show: true, dashboardId })()
  await settled()
  const typed = title()
  typed.value = 'My drills'
  typed.dispatchEvent(new Event('input', { bubbles: true }))
  await settled()
  retries()[0]?.click()
  await settled()
  expect(retries()).toHaveLength(0)
  expect(failing.asked).toBe(2)
  expect(title().value).toBe('My drills')
})
