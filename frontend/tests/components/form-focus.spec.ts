// A form a card's pencil opens at one field (useFormFocus): the field takes
// focus, its section scrolls in heading first and lights for 1.6 s, the light
// goes when the form closes; hover borders wait for the pointer to move.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import { useFormFocus } from '../../src/lib/formFocus'

let scope: ReturnType<typeof effectScope> | undefined
let scrolled: [Element, ScrollIntoViewOptions | boolean | undefined][] = []

beforeEach(() => {
  vi.useFakeTimers()
  scrolled = []
  vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function (
    this: Element,
    options?: ScrollIntoViewOptions | boolean,
  ) {
    scrolled.push([this, options])
  })
})
afterEach(() => {
  scope?.stop()
  vi.useRealTimers()
  document.body.innerHTML = ''
})

function setup(focus: string | null = 'price') {
  document.body.innerHTML = `
    <form>
      <section data-section="details"><label data-focus="quantity"><input id="quantity"></label></section>
      <section data-section="purchase"><label data-focus="price"><input id="price"></label></section>
    </form>`
  const element = document.querySelector('form') as HTMLElement
  const form = ref<HTMLElement | null>(null)
  const show = ref(false)
  scope = effectScope()
  const state = scope.run(() => useFormFocus(form, () => focus, show))!
  return { element, form, show, state }
}

describe('a form opened at a field', () => {
  it('focuses the field once the form is in, and scrolls its section in heading first', async () => {
    const { element, form, show } = setup()
    show.value = true
    await nextTick()
    form.value = element
    await nextTick()
    vi.runOnlyPendingTimers()
    expect(document.activeElement?.id).toBe('price')
    const section = element.querySelector('[data-section="purchase"]')
    const field = element.querySelector('[data-focus="price"]')
    expect(scrolled).toEqual([
      [section, { block: 'start' }],
      [field, { block: 'nearest' }],
    ])
  })

  it('lights the section for 1.6 s', async () => {
    const { element, form, show, state } = setup()
    form.value = element
    show.value = true
    await nextTick()
    state.focusField()
    expect(state.flashing.value).toBe('purchase')
    vi.advanceTimersByTime(1500)
    expect(state.flashing.value).toBe('purchase')
    vi.advanceTimersByTime(200)
    expect(state.flashing.value).toBeNull()
  })

  it('puts the light out as the form closes, and a reopened form keeps its own for 1.6 s', async () => {
    const { element, form, show, state } = setup()
    form.value = element
    show.value = true
    await nextTick()
    state.focusField()
    vi.advanceTimersByTime(500)
    show.value = false
    await nextTick()
    expect(state.flashing.value).toBeNull()
    show.value = true
    await nextTick()
    vi.advanceTimersByTime(100)
    state.focusField()
    // The first light's 1.6 s are over by now; the second one's are not.
    vi.advanceTimersByTime(1100)
    expect(state.flashing.value).toBe('purchase')
  })

  it('does nothing without a field asked for', async () => {
    const { element, form, show, state } = setup(null)
    form.value = element
    show.value = true
    await nextTick()
    state.focusField()
    expect(state.flashing.value).toBeNull()
    expect(scrolled).toEqual([])
  })
})

describe('hover borders', () => {
  it('wait for the pointer to really move, each time the form opens', async () => {
    const { show, state } = setup()
    show.value = true
    await nextTick()
    state.onPointerMove({ movementX: 0, movementY: 0 } as PointerEvent)
    expect(state.pointerMoved.value).toBe(false)
    state.onPointerMove({ movementX: 0, movementY: 3 } as PointerEvent)
    expect(state.pointerMoved.value).toBe(true)
    show.value = false
    await nextTick()
    show.value = true
    await nextTick()
    expect(state.pointerMoved.value).toBe(false)
  })
})
