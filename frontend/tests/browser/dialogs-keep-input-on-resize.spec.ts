import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/modals.css'
import { AppScaffold, menuItem, navIcons } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { type Component, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

// A window resized across the phone breakpoint (768px) while a dialog is
// open turns the dialog from a centred card into a bottom sheet and back,
// and loses nothing: the dialog stays open, what was typed in it stays, the
// focus stays in the field. A dialog of each kind where something is typed
// (a form, a picker, a name, a note), under the app's scaffold (phone tabs
// and all, as App.vue sets it up): the scaffold keeps the page, so the
// dialogs not listed here keep theirs the same way.

// Whatever a dialog asks the API for when it opens: an empty answer, but
// the settings and what the two things in a bulk edit have now.
const answers = vi.hoisted(() => ({
  empty: async () => ({ items: [], limit: 50, total: 0 }),
  settings: async () => ({ default_currency: 'EUR' }),
  bulkEditThings: async () => ({
    count: 2,
    changing: 0,
    unchanged: 0,
    rows: [],
    more_rows: 0,
    conflicts: [],
    more_conflicts: 0,
    edit_id: null,
    summary: {
      fields: [{ key: 'name', label: 'Name', value: null, mixed: true }],
      tags: [],
      classes: [],
    },
  }),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  const api = new Proxy(real.api as Record<string | symbol, unknown>, {
    get: (_target, key) =>
      key === 'settings' || key === 'bulkEditThings' ? answers[key] : answers.empty,
  })
  return { ...real, api }
})

import AddClassModal from '../../src/components/AddClassModal.vue'
import BulkEditModal from '../../src/components/BulkEditModal.vue'
import ListDescriptionModal from '../../src/components/ListDescriptionModal.vue'
import ListNameModal from '../../src/components/ListNameModal.vue'
import MaintenanceModal from '../../src/components/MaintenanceModal.vue'
import MoveModal from '../../src/components/MoveModal.vue'
import NewWorkspaceModal from '../../src/components/NewWorkspaceModal.vue'
import StatusNoteModal from '../../src/components/StatusNoteModal.vue'
import TagEditDialog from '../../src/components/TagEditDialog.vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'

const thing = {
  id: 't-drill',
  parent_id: null,
  name: 'Drill',
  asset_id: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  tags: [],
  notes: null,
  path: [],
  children_count: 0,
  descendants_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  applied_classes: [],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: false,
  slot: null,
  photos_count: 0,
  documents_count: 0,
  created_at: '2026-11-29T10:00:00Z',
  updated_at: '2026-11-29T10:00:00Z',
}
const tag = {
  id: 'g-tools',
  name: 'Tools',
  parent_id: null,
  color: null,
  icon: null,
  things_count: 0,
}
const save = async () => undefined

// Bulk edit keeps every field as it is until one is set: its rows' Set first.
async function setEveryField(dialog: HTMLDialogElement) {
  for (const button of dialog.querySelectorAll<HTMLButtonElement>('button[aria-label^="Set "]'))
    button.click()
  await settle()
}

type Prepare = (dialog: HTMLDialogElement) => Promise<void>
const dialogs: [
  name: string,
  component: Component,
  props: Record<string, unknown>,
  prepare?: Prepare,
][] = [
  ['Add thing', ThingFormModal, {}],
  ['Edit thing', ThingFormModal, { thing }],
  ['Maintenance', MaintenanceModal, { thingId: thing.id }],
  ['Move', MoveModal, { thing }],
  ['Add a class', AddClassModal, { thing }],
  ['Tag', TagEditDialog, { tag, tags: [tag], workspace: 'w-home' }],
  ['List name', ListNameModal, { title: 'New list', action: 'Create', save }],
  ['List description', ListDescriptionModal, { initial: null, save }],
  ['Bulk edit', BulkEditModal, { count: 2, ids: ['t-1', 't-2'] }, setEveryField],
  ['Status note', StatusNoteModal, { status: 'gone', busy: false, failure: '', note: true }],
  ['New workspace', NewWorkspaceModal, {}],
]

const DESKTOP = [1280, 800] as const
const PHONE = [600, 800] as const
const TYPED = 'Typed before the resize'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  await flushPromises()
  document.body.innerHTML = ''
  await page.viewport(800, 600)
})

// A resize lands, the media queries answer and the page settles.
async function settle() {
  await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
  await flushPromises()
  await new Promise((done) => setTimeout(done, 250))
}

async function open(component: Component, props: Record<string, unknown>, prepare?: Prepare) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { render: () => null } }],
  })
  await router.push('/things')
  const shown = ref(false)
  wrapper = mount(
    {
      render: () =>
        h(
          AppScaffold,
          {
            authenticated: true,
            brandName: 'Thing',
            nav: [
              menuItem('Dashboard', '/', navIcons.dashboard, { phoneTab: true }),
              menuItem('Things', '/things', navIcons.inventory, { phoneTab: true }),
            ],
            persistSidebar: false,
            phoneTabs: true,
            phoneTabsMore: 'always',
            phoneTabsStyle: 'floating',
          },
          {
            default: () =>
              h(component, {
                ...props,
                show: shown.value,
                'onUpdate:show': (value: boolean) => (shown.value = value),
              }),
          },
        ),
    },
    { attachTo: document.body, global: { plugins: [createPinia(), router] } },
  )
  await settle()
  shown.value = true
  await settle()
  const dialog = document.querySelector<HTMLDialogElement>('dialog.ik-modal[open]')
  expect(dialog, 'the dialog opened').toBeTruthy()
  await prepare?.(dialog!)
  const field = dialog!.querySelector<HTMLInputElement | HTMLTextAreaElement>(
    'input:is([type="text"], [type="search"], :not([type])):not([readonly]):not([disabled]), textarea:not([readonly])',
  )
  expect(field, 'a field to type in').toBeTruthy()
  return field!
}

function expectKept(field: HTMLInputElement | HTMLTextAreaElement, where: string) {
  expect(field.isConnected, `${where}: the same field is still there`).toBe(true)
  expect(field.closest('dialog')?.open, `${where}: the dialog is open`).toBe(true)
  expect(field.value, `${where}: what was typed`).toBe(TYPED)
  expect(document.activeElement, `${where}: the focus`).toBe(field)
}

describe.each(dialogs)('%s', (_name, component, props, prepare) => {
  it('keeps what was typed when the window goes from desktop to phone and back', async () => {
    await page.viewport(...DESKTOP)
    const field = await open(component, props, prepare)
    await userEvent.fill(field, TYPED)
    await settle()
    expectKept(field, 'typed')
    await page.viewport(...PHONE)
    await settle()
    expectKept(field, 'at 600px')
    expect(
      field.closest('dialog')?.classList.contains('ik-modal--sheet'),
      'a sheet on the phone',
    ).toBe(true)
    await page.viewport(...DESKTOP)
    await settle()
    expectKept(field, 'back at 1280px')
  })

  it('keeps what was typed when the window goes from phone to desktop', async () => {
    await page.viewport(...PHONE)
    const field = await open(component, props, prepare)
    await userEvent.fill(field, TYPED)
    await settle()
    await page.viewport(...DESKTOP)
    await settle()
    expectKept(field, 'at 1280px')
  })
})
