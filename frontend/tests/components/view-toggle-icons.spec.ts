// The Things page's view switch (Tree · Cards, Rows elsewhere) draws each
// view as what it shows: Tree is the kit's tree glyph (nested rows), not the
// map pin of Places it used to borrow, and no two segments look alike.
import { icons } from '@inator3000/ui-kit/v2'
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { h } from 'vue'
import ViewToggle from '../../src/components/ViewToggle.vue'
import type { ThingView } from '../../src/lib/view'

const mounted: { unmount(): void }[] = []
afterEach(() => {
  for (const one of mounted.splice(0)) one.unmount()
})

/** An icon's drawing: the shapes inside its svg. */
function drawing(icon: unknown): string {
  const wrapper = mount({ render: () => h(icon as never) })
  mounted.push(wrapper)
  return wrapper.find('svg').element.innerHTML
}

/** Each segment's name and the drawing it shows. */
function segments(props: Record<string, unknown>): [string, string][] {
  const modelValue: ThingView = props.tree ? 'tree' : 'rows'
  const wrapper = mount(ViewToggle, {
    props: { ...props, modelValue },
    attachTo: document.body,
  })
  mounted.push(wrapper)
  return wrapper
    .findAll('[role="radio"], button')
    .map((one) => [
      (one.attributes('aria-label') ?? one.text()).trim(),
      one.find('svg').element?.innerHTML ?? '',
    ])
}

describe('ViewToggle', () => {
  it('draws Tree with the tree glyph, not the Places pin, unlike Cards and Table', () => {
    const shown = segments({ tree: true, table: true })
    expect(shown.map(([name]) => name)).toEqual(['Tree', 'Cards', 'Table'])
    const [tree, cards, table] = shown.map(([, svg]) => svg)
    expect(tree).toBe(drawing(icons.treeView))
    expect(tree).not.toBe(drawing(icons.places))
    expect(new Set([tree, cards, table]).size).toBe(3)
  })

  it('keeps Rows with the rows glyph where the first view is rows', () => {
    const shown = segments({ table: true })
    expect(shown.map(([name]) => name)).toEqual(['Rows', 'Cards', 'Table'])
    expect(shown[0]?.[1]).toBe(drawing(icons.rowsView))
  })
})
