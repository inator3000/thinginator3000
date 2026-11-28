// Settings → Tags: the workspace's tags as a tree, each a step in from the
// tag it sits under, its chip as a Thing shows it. Edit puts a tag under
// another (never under itself or a tag under it), or under a new tag typed
// in, and gives it an icon and a colour; a viewer has no Edit. What the
// server refuses (a sixth level) is said in the dialog.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  api: { tags: vi.fn(), createTag: vi.fn(), updateTag: vi.fn() },
  success: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...mocks.api } }
})
vi.mock('@inator/ui-kit/v2', async (original) => ({
  ...(await original<typeof import('@inator/ui-kit/v2')>()),
  useToast: () => ({ success: mocks.success, error: vi.fn(), warning: vi.fn() }),
}))

import type { Tag } from '../../src/api/contracts'
import { resetTagLooks, tagLook } from '../../src/lib/tagLooks'
import WorkspaceTags from '../../src/views/settings/WorkspaceTags.vue'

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

beforeEach(() => {
  resetTagLooks()
  mocks.api.tags.mockResolvedValue([cables, electronics, garden, usb])
  mocks.api.updateTag.mockImplementation(async (tagId: string, patch: Partial<Tag>) => ({
    ...[cables, electronics, garden, usb].find((tag) => tag.id === tagId),
    ...patch,
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function open(canEdit = true) {
  wrapper = mount(WorkspaceTags, { props: { id: 'w1', canEdit }, attachTo: document.body })
  await flushPromises()
  return wrapper
}

const rows = () =>
  [...document.body.querySelectorAll<HTMLElement>('.t-tag-row')].map((row) => ({
    name: row.querySelector('.ik-chip')?.textContent?.trim(),
    depth: row.style.getPropertyValue('--t-tag-depth'),
  }))

function button(label: string, within: ParentNode = document.body): HTMLButtonElement {
  const found = [...within.querySelectorAll<HTMLButtonElement>('button')].find(
    (candidate) =>
      candidate.getAttribute('aria-label') === label || candidate.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no button ${label}`)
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

describe('Settings: Tags', () => {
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
  })

  it('never offers a tag itself or a tag under it to go under', async () => {
    await open()
    button('Edit Cables').click()
    await flushPromises()
    expect(underField().props('options')).toEqual([
      { label: 'Electronics', value: id(1) },
      { label: 'Garden', value: id(4) },
    ])
    expect(underField().props('modelValue')).toBe(id(1))
  })

  it('saves a colour and an icon, and only what changed', async () => {
    await open()
    button('Edit Garden').click()
    await flushPromises()
    wrapper!.findComponent({ name: 'IconPicker' }).vm.$emit('update:modelValue', 'tools')
    await flushPromises()
    button('Green', dialog()).click()
    await flushPromises()
    // The chip in the dialog shows it before it is saved.
    const preview = dialog().querySelector<HTMLElement>('.t-tag-preview .ik-chip')
    expect(preview?.style.getPropertyValue('--ik-chip-color')).toBe('#30a46c')
    expect(button('Green', dialog()).getAttribute('aria-checked')).toBe('true')
    expect(button('No colour', dialog()).getAttribute('aria-checked')).toBe('false')
    button('Save', dialog()).click()
    await flushPromises()

    expect(mocks.api.updateTag).toHaveBeenCalledWith(id(4), { icon: 'tools', color: 'green' })
    expect(mocks.success).toHaveBeenCalledWith('Tag saved')
    // The list is read again.
    expect(mocks.api.tags).toHaveBeenCalledTimes(2)
  })

  it('takes a colour away and puts a tag at the top', async () => {
    await open()
    button('Edit Electronics').click()
    await flushPromises()
    button('No colour', dialog()).click()
    await flushPromises()
    button('Save', dialog()).click()
    await flushPromises()
    expect(mocks.api.updateTag).toHaveBeenCalledWith(id(1), { color: null })

    button('Edit Cables').click()
    await flushPromises()
    underField().vm.$emit('update:modelValue', null)
    await flushPromises()
    button('Save', dialog()).click()
    await flushPromises()
    expect(mocks.api.updateTag).toHaveBeenLastCalledWith(id(2), { parent_id: null })
  })

  it('puts a tag under a new tag typed in', async () => {
    mocks.api.createTag.mockResolvedValue({ ...garden, id: id(9), name: 'Outdoor' })
    await open()
    button('Edit Garden').click()
    await flushPromises()
    const input = underField().find('input')
    await input.setValue('Outdoor')
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    button('Save', dialog()).click()
    await flushPromises()

    expect(mocks.api.createTag).toHaveBeenCalledWith({ name: 'Outdoor' })
    expect(mocks.api.updateTag).toHaveBeenCalledWith(id(4), { parent_id: id(9) })
  })

  it('says what the server refused and keeps the dialog open', async () => {
    mocks.api.updateTag.mockRejectedValue(
      Object.assign(new Error('Tags go at most 5 levels deep'), {
        status: 409,
        detail: { code: 'tag.too_deep', message: 'Tags go at most 5 levels deep' },
      }),
    )
    await open()
    button('Edit Garden').click()
    await flushPromises()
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
    expect(() => button('Edit Garden')).toThrow()
  })
})
