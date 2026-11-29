// The Tags page's list in Chromium: each level of the tree starts one step
// (22px, the kit's row indent) right of the tag it sits under; the Edit dialog's colours stand on one line,
// each a 28px target, at 1280 and on a 390px phone, and the chosen one is
// marked; the arrow keys move the pick from one colour to the next.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import type { Tag } from '../../src/api/contracts'

const tags: Tag[] = [
  {
    id: 't1',
    name: 'Electronics',
    things_count: 0,
    parent_id: null,
    icon: 'laptop',
    color: 'blue',
  },
  { id: 't2', name: 'Cables', things_count: 3, parent_id: 't1', icon: '🔌', color: 'green' },
  { id: 't3', name: 'USB', things_count: 1, parent_id: 't2', icon: null, color: null },
]
const api = vi.hoisted(() => ({ tags: vi.fn(), updateTag: vi.fn(), createTag: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import WorkspaceTags from '../../src/views/tags/WorkspaceTags.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open() {
  api.tags.mockResolvedValue(tags)
  wrapper = mount(WorkspaceTags, { props: { id: 'w1', canEdit: true }, attachTo: document.body })
  await flushPromises()
}

const chipLeft = (name: string) => {
  const chip = [...document.querySelectorAll<HTMLElement>('.t-tag-row .ik-chip')].find((one) =>
    one.textContent?.includes(name),
  )
  if (!chip) throw new Error(`no chip ${name}`)
  return chip.getBoundingClientRect().left
}

describe.each([
  [1280, 800],
  [390, 844],
])('Tags at %ipx', (width, height) => {
  it('steps each level in and lays the colours on one line', async () => {
    await page.viewport(width, height)
    await open()
    expect(Math.round(chipLeft('Cables') - chipLeft('Electronics'))).toBe(22)
    expect(Math.round(chipLeft('USB') - chipLeft('Cables'))).toBe(22)

    const edit = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
      (button) => button.getAttribute('aria-label') === 'Edit Cables',
    )
    edit!.click()
    await flushPromises()
    await new Promise((done) => setTimeout(done, 300))
    const swatches = [...document.querySelectorAll<HTMLElement>('.t-tag-color')]
    expect(swatches).toHaveLength(10)
    const tops = new Set(swatches.map((one) => Math.round(one.getBoundingClientRect().top)))
    expect(tops.size).toBe(1)
    for (const one of swatches) {
      const box = one.getBoundingClientRect()
      expect([Math.round(box.width), Math.round(box.height)]).toEqual([28, 28])
    }
    const green = swatches.find((one) => one.title === 'Green')!
    expect(getComputedStyle(green).borderTopColor).not.toBe('rgba(0, 0, 0, 0)')

    // The colours are one radio group: the arrow keys move the pick along.
    const greenRadio = green.querySelector<HTMLInputElement>('input[type="radio"]')!
    greenRadio.focus()
    await userEvent.keyboard('{ArrowRight}')
    await flushPromises()
    const picked = document.activeElement as HTMLInputElement
    expect(picked.getAttribute('aria-label')).toBe('Teal')
    expect(picked.checked).toBe(true)
    expect(greenRadio.checked).toBe(false)
  })
})
