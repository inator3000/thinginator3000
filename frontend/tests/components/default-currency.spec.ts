// Settings → Currency: owners pick the workspace's default currency; editors
// and viewers see it but get no picker that would only answer 403.
import { flushPromises, mount } from '@vue/test-utils'
import { NMessageProvider } from 'naive-ui'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'UAH' })),
  updateSettings: vi.fn(async (data: { default_currency: string }) => data),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import DefaultCurrencyCard from '../../src/components/DefaultCurrencyCard.vue'

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

async function open(role: 'owner' | 'editor' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role }],
    default_workspace_id: 'w1',
  })
  const host = defineComponent({ render: () => h(NMessageProvider, () => h(DefaultCurrencyCard)) })
  wrapper = mount(host, { attachTo: document.body })
  await flushPromises()
  return wrapper.findAllComponents({ name: 'ComboBox' })[0]
}

describe('the default currency card', () => {
  it('lets an owner pick another default', async () => {
    const select = await open('owner')
    expect(select.props('modelValue')).toBe('UAH')
    expect(select.props('disabled')).toBe(false)
    select.vm.$emit('update:modelValue', 'EUR')
    await flushPromises()
    expect(api.updateSettings).toHaveBeenCalledExactlyOnceWith({ default_currency: 'EUR' })
  })

  it('shows members who are not owners the default without a picker', async () => {
    const select = await open('editor')
    expect(select.props('modelValue')).toBe('UAH')
    expect(select.props('disabled')).toBe(true)
    expect(document.body.textContent).toContain('The workspace’s owners change it.')
    select.vm.$emit('update:modelValue', 'EUR')
    await flushPromises()
    expect(api.updateSettings).not.toHaveBeenCalled()
  })
})
