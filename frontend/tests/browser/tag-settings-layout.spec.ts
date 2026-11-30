// The Tags page's list in Chromium: each level of the tree starts one step
// (22px, the kit's row indent) right of the tag it sits under; the Edit dialog's colours stand on one line,
// each a 28px target, at 1280 and on a 390px phone, and the chosen one is
// marked; the arrow keys move the pick from one colour to the next. As on
// Classes, a row lights up under the pointer, and its ⋯ shows on hover or
// when the keyboard reaches it, Edit and Delete from the keys alone; New tag
// and the search fit a phone.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ConfirmHost } from '@inator/ui-kit/v2'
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
const api = vi.hoisted(() => ({
  tags: vi.fn(),
  updateTag: vi.fn(),
  createTag: vi.fn(),
  deleteTag: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import WorkspaceTags from '../../src/views/tags/WorkspaceTags.vue'

let wrapper: ReturnType<typeof mount> | undefined
let host: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  host?.unmount()
  host = undefined
  document.body.innerHTML = ''
})

async function open() {
  api.tags.mockResolvedValue(tags)
  wrapper = mount(WorkspaceTags, { props: { id: 'w1', canEdit: true }, attachTo: document.body })
  host = mount(ConfirmHost, { attachTo: document.body })
  await flushPromises()
}

const row = (name: string) => {
  const found = [...document.querySelectorAll<HTMLElement>('.t-tag-row')].find((one) =>
    one.querySelector('.ik-chip')?.textContent?.includes(name),
  )
  if (!found) throw new Error(`no row ${name}`)
  return found
}
const settle = () => new Promise((done) => setTimeout(done, 300))
const shows = (element: Element) => getComputedStyle(element).opacity === '1'
const lit = (element: Element) =>
  getComputedStyle(element, '::before').backgroundColor !== 'rgba(0, 0, 0, 0)'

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

    row('Cables').querySelector<HTMLButtonElement>('button.ik-row__main')!.click()
    await flushPromises()
    await settle()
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

  it('lights a row under the pointer and shows its ⋯ there, hidden at rest', async () => {
    await page.viewport(width, height)
    await open()
    const cables = row('Cables')
    const actions = cables.querySelector('.ik-row__actions')!
    expect(shows(actions)).toBe(false)
    expect(lit(cables)).toBe(false)
    await userEvent.hover(cables)
    await settle()
    expect(shows(actions)).toBe(true)
    expect(lit(cables)).toBe(true)
  })

  it('reaches a row and its ⋯ from the keyboard, and asks before a Delete', async () => {
    await page.viewport(width, height)
    await open()
    const main = row('Cables').querySelector<HTMLButtonElement>('button.ik-row__main')!
    main.focus()
    await userEvent.keyboard('{Tab}')
    const trigger = document.activeElement as HTMLElement
    expect(trigger.getAttribute('aria-label')).toBe('Cables actions')
    await settle()
    expect(shows(row('Cables').querySelector('.ik-row__actions')!)).toBe(true)
    await userEvent.keyboard('{Enter}')
    await flushPromises()
    const menu = document.getElementById(trigger.getAttribute('aria-controls') ?? '')!
    const items = [...menu.querySelectorAll<HTMLElement>('[role="menuitem"]')]
    expect(items.map((one) => one.textContent?.trim())).toEqual(['Edit', 'Delete'])
    await vi.waitFor(() => expect(items).toContain(document.activeElement))
    while (document.activeElement !== items[1]) await userEvent.keyboard('{ArrowDown}')
    await userEvent.keyboard('{Enter}')
    await flushPromises()
    const question = await vi.waitFor(() => {
      const open = document.querySelector<HTMLElement>('dialog.ik-confirm[open]')
      if (!open) throw new Error('no question')
      return open
    })
    expect(question.textContent).toContain('Remove from 3 things and delete?')
    await userEvent.keyboard('{Escape}')
    await flushPromises()
    expect(api.deleteTag).not.toHaveBeenCalled()
  })

  it('fits New tag and the search in the width, the page never wider', async () => {
    await page.viewport(width, height)
    await open()
    const newTag = [...document.querySelectorAll<HTMLElement>('button, a')].find(
      (one) =>
        one.textContent?.trim() === 'New tag' || one.getAttribute('aria-label') === 'New tag',
    )
    expect(newTag).toBeDefined()
    const search = document.querySelector<HTMLElement>('input[aria-label="Search tags"]')!
    for (const one of [newTag!, search]) {
      const box = one.getBoundingClientRect()
      expect(box.width).toBeGreaterThan(0)
      expect(box.right).toBeLessThanOrEqual(window.innerWidth)
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  })
})
