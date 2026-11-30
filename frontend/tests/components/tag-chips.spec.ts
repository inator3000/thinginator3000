// A tag's chip on a Thing's page draws its icon before its name and the chip
// in its color, as set on the Tags page; a tag with neither is drawn as
// every tag was: the tag glyph, the chip's own gray.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({ tags: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { Thing } from '../../src/api/contracts'
import ThingNotesCard from '../../src/components/ThingNotesCard.vue'
import { resetTagLooks, tagColorCss } from '../../src/lib/tagLooks'

const kettle = {
  id: '019f0000-0000-7000-8000-0000000000c1',
  name: 'Kettle',
  notes: '',
  tags: ['Kitchen', 'Spare'],
} as unknown as Thing

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  resetTagLooks()
  api.tags.mockResolvedValue([
    { id: 't1', name: 'kitchen', things_count: 1, parent_id: null, icon: '🍳', color: 'orange' },
    { id: 't2', name: 'Spare', things_count: 1, parent_id: null, icon: null, color: null },
  ])
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

async function chips() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(ThingNotesCard, { props: { thing: kettle }, global: { plugins: [router] } })
  await flushPromises()
  return Object.fromEntries(
    wrapper
      .findAll('.ik-chip')
      .map((chip) => [chip.find('.ik-chip__label').text(), chip.element as HTMLElement]),
  )
}

describe('Tag chips', () => {
  it('draw a tag in its icon and colour, whatever the case of its name', async () => {
    const { Kitchen } = await chips()
    expect(Kitchen.textContent).toContain('🍳')
    expect(Kitchen.style.getPropertyValue('--ik-chip-color')).toBe(tagColorCss('orange'))
  })

  it('draw a tag without an icon or a colour as before', async () => {
    const { Spare } = await chips()
    expect(Spare.style.getPropertyValue('--ik-chip-color')).toBe('')
    expect(Spare.querySelector('svg')).not.toBeNull()
  })

  it('draw plain chips when the tags cannot be read', async () => {
    api.tags.mockRejectedValue(new Error('down'))
    const { Kitchen } = await chips()
    expect(Kitchen.style.getPropertyValue('--ik-chip-color')).toBe('')
    expect(Kitchen.querySelector('svg')).not.toBeNull()
  })
})
