// The photo row's logic without its markup: where the row is (first, last,
// which photo), paging it a view at a time, re-measuring as it resizes or the
// photos change, and the arrows handing the keyboard focus over when the one
// pressed has no more to go; and files dropped on the card from outside.
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, nextTick, ref } from 'vue'
import { useFileDrop } from '../../src/lib/fileDrop'
import { usePhotoStrip } from '../../src/lib/photoStrip'

let wrapper: ReturnType<typeof mount> | undefined
const observers: {
  callback: () => void
  observe: ReturnType<typeof vi.fn>
  unobserve: ReturnType<typeof vi.fn>
  disconnect: ReturnType<typeof vi.fn>
}[] = []

beforeEach(() => {
  observers.length = 0
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe = vi.fn()
      unobserve = vi.fn()
      disconnect = vi.fn()
      constructor(public callback: () => void) {
        observers.push(this)
      }
    },
  )
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

/** A row `width` px wide showing `count` photos, scrolled to `left`. */
function row(width: number, count: number, left = 0) {
  const el = document.createElement('div')
  el.innerHTML = '<button id="thumb">photo</button>'
  document.body.append(el)
  Object.defineProperty(el, 'clientWidth', { value: width, configurable: true })
  Object.defineProperty(el, 'scrollWidth', { value: width * count, configurable: true })
  el.scrollLeft = left
  el.scrollBy = vi.fn()
  return el
}

function arrow(id: string) {
  const el = document.createElement('div')
  el.innerHTML = `<button id="${id}">${id}</button>`
  document.body.append(el)
  return el
}

function strip(count = ref(3)) {
  const scroller = ref<HTMLElement | null>(null)
  const prevNav = ref<HTMLElement | null>(null)
  const nextNav = ref<HTMLElement | null>(null)
  let state!: ReturnType<typeof usePhotoStrip>
  wrapper = mount(
    defineComponent({
      setup() {
        state = usePhotoStrip(scroller, prevNav, nextNav, () => count.value)
        return () => null
      },
    }),
  )
  return { scroller, prevNav, nextNav, count, state }
}

describe('the photo row', () => {
  it('says where it is as soon as it is in, and as it scrolls', async () => {
    const { scroller, state } = strip()
    expect(() => state.measure()).not.toThrow()
    const el = row(300, 3)
    scroller.value = el
    await nextTick()
    expect([state.atStart.value, state.atEnd.value, state.current.value]).toEqual([true, false, 0])
    el.scrollLeft = 300
    state.measure()
    expect([state.atStart.value, state.atEnd.value, state.current.value]).toEqual([false, false, 1])
    el.scrollLeft = 600
    state.measure()
    expect([state.atStart.value, state.atEnd.value, state.current.value]).toEqual([false, true, 2])
  })

  it('pages a whole view at a time', async () => {
    const { scroller, state } = strip()
    const el = row(300, 3)
    scroller.value = el
    await nextTick()
    state.page(1)
    state.page(-1)
    expect(el.scrollBy).toHaveBeenNthCalledWith(1, { left: 300, behavior: 'smooth' })
    expect(el.scrollBy).toHaveBeenNthCalledWith(2, { left: -300, behavior: 'smooth' })
  })

  it('measures again when the photos change, the row resizes or another row takes its place', async () => {
    const { scroller, count, state } = strip(ref(1))
    const el = row(300, 1)
    scroller.value = el
    await nextTick()
    expect(state.atEnd.value).toBe(true)
    expect(observers[0]!.observe).toHaveBeenCalledWith(el)
    // A photo joins: the row is wider once it renders.
    Object.defineProperty(el, 'scrollWidth', { value: 600, configurable: true })
    count.value = 2
    await nextTick()
    await nextTick()
    expect(state.atEnd.value).toBe(false)
    // Resized to show both.
    Object.defineProperty(el, 'clientWidth', { value: 600, configurable: true })
    observers[0]!.callback()
    expect(state.atEnd.value).toBe(true)
    const next = row(300, 3)
    scroller.value = next
    await nextTick()
    expect(observers[0]!.unobserve).toHaveBeenCalledWith(el)
    expect(observers[0]!.observe).toHaveBeenCalledWith(next)
    wrapper!.unmount()
    wrapper = undefined
    expect(observers[0]!.disconnect).toHaveBeenCalled()
  })
})

describe('the arrows', () => {
  async function arrows(left: number) {
    const parts = strip()
    const el = row(300, 3, left)
    parts.scroller.value = el
    parts.prevNav.value = arrow('prev')
    parts.nextNav.value = arrow('next')
    await nextTick()
    return { ...parts, el }
  }

  it('hand the focus to the other arrow when the pressed one reaches the start', async () => {
    const { el, state } = await arrows(300)
    document.getElementById('prev')!.focus()
    el.scrollLeft = 0
    state.measure()
    await nextTick()
    await nextTick()
    expect(document.activeElement?.id).toBe('next')
  })

  it('hand the focus to the other arrow when the pressed one reaches the end', async () => {
    const { el, state } = await arrows(300)
    document.getElementById('next')!.focus()
    el.scrollLeft = 600
    state.measure()
    await nextTick()
    await nextTick()
    expect(document.activeElement?.id).toBe('prev')
  })

  it('leave the focus where it is when it is not on the spent arrow', async () => {
    const { el, state } = await arrows(300)
    document.getElementById('thumb')!.focus()
    el.scrollLeft = 0
    state.measure()
    await nextTick()
    await nextTick()
    expect(document.activeElement?.id).toBe('thumb')
  })

  it('hand the focus to the row when the other arrow is gone too', async () => {
    const { el, state, nextNav } = await arrows(300)
    document.getElementById('prev')!.focus()
    nextNav.value!.remove()
    el.scrollLeft = 0
    state.measure()
    await nextTick()
    await nextTick()
    expect(document.activeElement?.id).toBe('thumb')
  })
})

describe('files dropped on the card', () => {
  const file = () => new File(['jpeg bytes'], 'image.jpg', { type: 'image/jpeg' })
  function drag(files: File[], extra: Record<string, unknown> = {}) {
    return {
      dataTransfer: { types: ['Files'], files, dropEffect: 'none' },
      preventDefault: vi.fn(),
      ...extra,
    } as unknown as DragEvent & { preventDefault: ReturnType<typeof vi.fn> }
  }

  it('are taken, the card lit while they are over it', () => {
    const onFiles = vi.fn()
    const drop = useFileDrop(() => false, onFiles)
    const over = drag([file()])
    drop.onDragOver(over)
    expect(over.preventDefault).toHaveBeenCalled()
    expect(over.dataTransfer!.dropEffect).toBe('copy')
    expect(drop.dragging.value).toBe(true)
    const files = [file()]
    const dropped = drag(files)
    drop.onDrop(dropped)
    expect(dropped.preventDefault).toHaveBeenCalled()
    expect(drop.dragging.value).toBe(false)
    expect(onFiles).toHaveBeenCalledExactlyOnceWith(files)
  })

  it('are refused while the card cannot take them', () => {
    const onFiles = vi.fn()
    const drop = useFileDrop(() => true, onFiles)
    const over = drag([file()])
    drop.onDragOver(over)
    expect(drop.dragging.value).toBe(false)
    const dropped = drag([file()])
    drop.onDrop(dropped)
    expect(dropped.preventDefault).not.toHaveBeenCalled()
    expect(onFiles).not.toHaveBeenCalled()
  })

  it('put the light out when the drag leaves the card, not when it moves within it', () => {
    const drop = useFileDrop(() => false, vi.fn())
    const card = document.createElement('div')
    const inner = document.createElement('span')
    card.append(inner)
    drop.onDragOver(drag([file()]))
    drop.onDragLeave(drag([], { currentTarget: card, relatedTarget: inner }))
    expect(drop.dragging.value).toBe(true)
    drop.onDragLeave(drag([], { currentTarget: card, relatedTarget: document.body }))
    expect(drop.dragging.value).toBe(false)
  })

  it('without files is not taken', () => {
    const onFiles = vi.fn()
    const drop = useFileDrop(() => false, onFiles)
    const dropped = drag([])
    drop.onDrop(dropped)
    expect(dropped.preventDefault).not.toHaveBeenCalled()
    expect(onFiles).not.toHaveBeenCalled()
  })
})
