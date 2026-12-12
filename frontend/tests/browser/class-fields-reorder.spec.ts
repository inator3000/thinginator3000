// A class's fields put in another order by their handles with the kit's
// reorder, in Chromium with the kit's and the app's styles, at a desktop's
// width and a phone's: a press on a handle and a move lift a copy of the
// field (its name in it) and drop it past the rows whose middles the pointer
// crossed, a mouse and a finger alike; on a focused handle ↑ and ↓ move it
// one place and focus stays on it. The order is the one the class saves.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { defineComponent, h, ref } from 'vue'
import ClassFieldsCard from '../../src/components/ClassFieldsCard.vue'
import { classPayload, emptyField, type FieldDraft } from '../../src/lib/classes'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

function open(names: string[]) {
  const fields = ref<FieldDraft[]>(names.map((name) => ({ ...emptyField(), name })))
  const Host = defineComponent({
    setup: () => () =>
      h(ClassFieldsCard, {
        fields: fields.value,
        'onUpdate:fields': (value: FieldDraft[]) => (fields.value = value),
        errors: {},
        empty: 'No fields',
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  return fields
}

const order = (fields: { value: FieldDraft[] }) => fields.value.map((field) => field.name)
const handle = (name: string) => {
  const node = document.querySelector<HTMLButtonElement>(`button[aria-label="Move ${name}"]`)
  if (!node) throw new Error(`no handle for ${name}`)
  return node
}
const row = (index: number) => {
  const node = document.querySelectorAll<HTMLElement>('[data-field-row]')[index]
  if (!node) throw new Error(`no row ${index}`)
  return node
}

// How far the page is scrolled. A pointer near the window's edge scrolls it
// (the kit's edge scroll, a frame at a time); on a phone the last field's
// handle starts below the fold, so any frame in the middle of a carry
// scrolls the page under the pointer.
const scrolled = () => document.scrollingElement?.scrollTop ?? 0

/**
 * A press on `name`'s handle, moves to `y` in steps, a lift: as a mouse or a
 * finger. The pointer follows the page as a finger does: every point is a
 * place on the page, sent where it is on the screen at that moment, so a
 * frame that scrolled the page in between does not leave the drop short of
 * the place meant.
 */
async function carry(name: string, y: () => number, pointerType: 'mouse' | 'touch') {
  const box = handle(name).getBoundingClientRect()
  const x = box.left + box.width / 2
  const start = box.top + box.height / 2 + scrolled()
  const init = { pointerId: 7, pointerType, isPrimary: true, bubbles: true, button: 0, clientX: x }
  const at = (onPage: number) => onPage - scrolled()
  handle(name).dispatchEvent(new PointerEvent('pointerdown', { ...init, clientY: at(start) }))
  await flushPromises()
  // Past the dead zone first: the field is lifted, the others make room.
  window.dispatchEvent(new PointerEvent('pointermove', { ...init, clientY: at(start + 8) }))
  const end = y() + scrolled()
  for (let step = 1; step <= 8; step += 1) {
    window.dispatchEvent(
      new PointerEvent('pointermove', { ...init, clientY: at(start + ((end - start) * step) / 8) }),
    )
    await flushPromises()
  }
  // Held: a copy of the field under the pointer, with its name, not the placeholder.
  const lifted = document.querySelector<HTMLElement>('body > .ik-reorder-lifted')
  expect(lifted?.querySelector<HTMLInputElement>('input')?.value).toBe(name)
  // At the end on the page as it is now, and up there: no frame between the two.
  window.dispatchEvent(new PointerEvent('pointermove', { ...init, clientY: at(end) }))
  window.dispatchEvent(new PointerEvent('pointerup', { ...init, clientY: at(end) }))
  await flushPromises()
  // The order changes once the drop has settled.
  await expect.poll(() => document.querySelector('body > .ik-reorder-lifted')).toBeNull()
}

describe.each([
  ['desktop', 1280, 800],
  ['phone', 390, 844],
] as const)('reordering the fields of a class (%s)', (_label, width, height) => {
  it('carries a field down past the rows a mouse passes the middle of', async () => {
    await page.viewport(width, height)
    const fields = open(['CPU', 'RAM', 'Storage', 'Hostname'])
    await flushPromises()
    // Down to just past the middle of the third row: CPU lands third.
    await carry(
      'CPU',
      () => {
        const third = row(2).getBoundingClientRect()
        return third.top + third.height / 2 + 4
      },
      'mouse',
    )
    await expect.poll(() => order(fields)).toEqual(['RAM', 'Storage', 'CPU', 'Hostname'])
    // The rows on the page are in that order too.
    const shown = [...document.querySelectorAll<HTMLInputElement>('[data-field-row] input')]
      .filter((input) => input.getAttribute('aria-label')?.endsWith(' name'))
      .map((input) => input.value)
    expect(shown).toEqual(['RAM', 'Storage', 'CPU', 'Hostname'])
    // And the class saves it.
    const payload = classPayload({ name: 'Server', description: '', fields: fields.value })
    expect(payload.fields.map((field) => field.name)).toEqual(['RAM', 'Storage', 'CPU', 'Hostname'])
  })

  it('carries a field up with a finger, without scrolling the page', async () => {
    await page.viewport(width, height)
    const fields = open(['CPU', 'RAM', 'Storage', 'Hostname'])
    await flushPromises()
    expect(getComputedStyle(handle('Hostname')).touchAction).toBe('none')
    await carry('Hostname', () => row(0).getBoundingClientRect().top + 4, 'touch')
    await expect.poll(() => order(fields)).toEqual(['Hostname', 'CPU', 'RAM', 'Storage'])
  })

  it('moves the field on a focused handle with ↑ and ↓, keeping focus there', async () => {
    await page.viewport(width, height)
    const fields = open(['CPU', 'RAM', 'Storage'])
    await flushPromises()
    handle('CPU').focus()
    await userEvent.keyboard('{ArrowDown}')
    await flushPromises()
    expect(order(fields)).toEqual(['RAM', 'CPU', 'Storage'])
    expect(document.activeElement).toBe(handle('CPU'))
    await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
    await flushPromises()
    expect(order(fields)).toEqual(['RAM', 'Storage', 'CPU'])
    await userEvent.keyboard('{ArrowDown}')
    await flushPromises()
    // The last place: nowhere further.
    expect(order(fields)).toEqual(['RAM', 'Storage', 'CPU'])
    await userEvent.keyboard('{ArrowUp}')
    await flushPromises()
    expect(order(fields)).toEqual(['RAM', 'CPU', 'Storage'])
    expect(document.activeElement).toBe(handle('CPU'))
    // Told to a screen reader as a drop is.
    await expect.poll(() => document.body.textContent).toContain('CPU moved to position 2 of 3')
  })

  it('keeps the handle beside the menu, level with the name input', async () => {
    await page.viewport(width, height)
    open(['CPU'])
    await flushPromises()
    const grip = handle('CPU').getBoundingClientRect()
    const menu = document.querySelector('[aria-label="Field actions"]')?.getBoundingClientRect()
    const name = document.querySelector('[aria-label="Field 1 name"]')?.getBoundingClientRect()
    if (!menu || !name) throw new Error('no menu or name input')
    expect(grip.width).toBeGreaterThanOrEqual(32)
    expect(grip.right).toBeLessThanOrEqual(menu.left + 1)
    expect(Math.abs(grip.top + grip.height / 2 - (name.top + name.height / 2))).toBeLessThan(3)
    expect(grip.right).toBeLessThanOrEqual(width)
  })
})
