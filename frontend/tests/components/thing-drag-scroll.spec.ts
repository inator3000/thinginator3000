// The wheel does nothing during a native drag: a Thing dragged towards the
// edge of the page's scroller moves it, the nearer the edge the faster, and
// the middle leaves it be.
import { describe, expect, it } from 'vitest'
import { SCROLL_EDGE, SCROLL_STEP, edgeScroll } from '../../src/lib/thingDrag'

describe('edgeScroll', () => {
  it('leaves the scroller alone away from its edges', () => {
    expect(edgeScroll(300, 0, 600)).toBe(0)
    expect(edgeScroll(SCROLL_EDGE, 0, 600)).toBe(0)
    expect(edgeScroll(600 - SCROLL_EDGE, 0, 600)).toBe(0)
  })

  it('scrolls up near the top and down near the bottom, faster at the edge', () => {
    const nearTop = edgeScroll(SCROLL_EDGE / 2, 0, 600)
    expect(nearTop).toBeLessThan(0)
    expect(edgeScroll(0, 0, 600)).toBe(-SCROLL_STEP)
    expect(edgeScroll(0, 0, 600)).toBeLessThan(nearTop)

    const nearBottom = edgeScroll(600 - SCROLL_EDGE / 2, 0, 600)
    expect(nearBottom).toBeGreaterThan(0)
    expect(edgeScroll(600, 0, 600)).toBe(SCROLL_STEP)
    expect(edgeScroll(600, 0, 600)).toBeGreaterThan(nearBottom)
  })

  it('measures from the scroller, not the page', () => {
    expect(edgeScroll(110, 100, 700)).toBeLessThan(0)
    expect(edgeScroll(690, 100, 700)).toBeGreaterThan(0)
    expect(edgeScroll(400, 100, 700)).toBe(0)
  })
})
