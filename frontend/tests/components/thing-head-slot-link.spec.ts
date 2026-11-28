// The header chip «Fills RAM of its Computer» says which Thing the slot is of
// by linking to it: a press opens the Thing it is installed in. Without that
// Thing to show (none on its path), the chip is the same chip, not a link.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import ThingHeader from '../../src/components/ThingHeader.vue'
import { thing } from './lists-support'

const RACK = { id: '019f0000-0000-7000-8000-0000000000a1', name: 'Rack', status: 'owned' }
const PC = { id: '019f0000-0000-7000-8000-0000000000c1', name: 'Gaming PC', status: 'owned' }
const SLOT = {
  field_id: '019f0000-0000-7000-8000-0000000000f1',
  field_name: 'RAM',
  class_id: '019f0000-0000-7000-8000-0000000000b1',
  class_name: 'Computer',
  accepts_classes: [],
  off_class: false,
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function header(fields: Record<string, unknown>) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  wrapper = mount(ThingHeader, {
    props: {
      thing: { ...thing('DIMM'), status: 'owned', details_shown: false, ...fields } as never,
      lists: [],
    },
    global: { plugins: [router, createPinia()] },
    attachTo: document.body,
  })
  await flushPromises()
  return router
}

const slotChip = () =>
  [...document.querySelectorAll('.ik-chip')].find((one) => one.textContent?.includes('Fills RAM'))

describe('the slot chip in the Thing header', () => {
  it('is a link to the Thing it is installed in, named in its label', async () => {
    const router = await header({ parent_id: PC.id, path: [RACK, PC], slot: SLOT })
    const chip = slotChip()
    expect(chip?.textContent?.trim()).toBe('Fills RAM of its Computer')
    const link = chip?.closest('a')
    expect(link?.getAttribute('href')).toBe(`/things/${PC.id}`)
    // Its name starts with what it shows, so a voice user can say it (WCAG 2.5.3).
    expect(link?.getAttribute('aria-label')).toBe('Fills RAM of its Computer, in Gaming PC')
    expect(link?.getAttribute('title')).toBe('In Gaming PC')

    link?.click()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe(`/things/${PC.id}`)
  })

  it('stays a plain chip when the Thing it is in is not there to open', async () => {
    await header({ parent_id: PC.id, path: [], slot: SLOT })
    const chip = slotChip()
    expect(chip?.textContent?.trim()).toBe('Fills RAM of its Computer')
    expect(chip?.closest('a')).toBeNull()
  })
})
