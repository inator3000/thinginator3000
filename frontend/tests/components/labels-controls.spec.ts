// The label page's stock and template pickers change how the labels look,
// not which Things they are for: the labels stay on the page and nothing is
// fetched again.
import { Select } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import LabelsView from '../../src/views/things/LabelsView.vue'
import { readScannedCode } from '../../src/lib/thingCodes'
import { decodeSvgQr } from './qr-support'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

it('keeps the labels when the stock or the template changes', async () => {
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
  } as never)
  const items = ['Drill', 'Box', 'Saw'].map((name, i) => ({
    id: `019f0000-0000-7000-8000-00000000000${i}`,
    name,
    asset_label: `000-00${i + 1}`,
    path: [{ name: 'Garage' }],
  }))
  api.getThing.mockImplementation(async (id: string) => items.find((one) => one.id === id))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/labels', query: { ids: items.map((one) => one.id).join(',') } })
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await vi.waitFor(() => expect(document.body.textContent).toContain('3 labels'))
  expect(api.getThing).toHaveBeenCalledTimes(3)

  const [stock, template] = wrapper.findAllComponents(Select)
  if (!stock || !template) throw new Error('the stock and template pickers')
  const other = (stock.props('options') as { value: string }[]).find(
    (one) => one.value !== stock.props('modelValue'),
  )!
  stock.vm.$emit('update:modelValue', other.value)
  await flushPromises()
  expect(router.currentRoute.value.query.format).toBe(other.value)

  const name = (template.props('options') as { value: string; label: string }[]).find(
    (one) => one.label === 'Name only',
  )!
  template.vm.$emit('update:modelValue', name.value)
  await flushPromises()
  expect(template.props('modelValue')).toBe(name.value)

  expect(api.getThing).toHaveBeenCalledTimes(3)
  expect(document.body.textContent).toContain('3 labels')
})

it("prints the workspace in the labels' codes only while Include workspace is on (off by default)", async () => {
  localStorage.clear()
  const home = '019f0000-0000-7000-8000-0000000000a1'
  workspaceStore.sync({
    workspaces: [
      { id: home, name: 'Home', kind: 'personal', role: 'owner' },
      {
        id: '019f0000-0000-7000-8000-0000000000a2',
        name: 'Garage',
        kind: 'shared',
        role: 'editor',
      },
    ],
    default_workspace_id: home,
  } as never)
  workspaceStore.setActiveWorkspace(home)
  const box = { id: '019f0000-0000-7000-8000-0000000000b1', name: 'Box', asset_label: '000-042' }
  api.getThing.mockResolvedValue(box)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/labels', query: { ids: box.id } })
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await vi.waitFor(() => expect(document.body.textContent).toContain('1 label'))
  // On screen and in the print copy, the same code.
  const codes = () =>
    [...document.querySelectorAll('svg[aria-label="QR code of Box"]')].map((svg) =>
      readScannedCode(decodeSvgQr(svg.outerHTML)!),
    )
  expect(codes()).toEqual([
    expect.objectContaining({ assetId: 42, workspace: null }),
    expect.objectContaining({ assetId: 42, workspace: null }),
  ])

  const label = [...document.querySelectorAll('label')].find(
    (one) => one.textContent?.trim() === 'Include workspace',
  )!
  document.getElementById(label.htmlFor)!.click()
  await flushPromises()
  expect(codes()).toEqual([
    expect.objectContaining({ assetId: 42, workspace: home }),
    expect.objectContaining({ assetId: 42, workspace: home }),
  ])
  expect(api.getThing).toHaveBeenCalledTimes(1)
})
