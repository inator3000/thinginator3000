// The Things page's first view is the tree where every other list has rows.
// Saved views and lists keep the value they always kept (`rows`): one saved
// as rows opens the Things page as the tree, a view saved from the tree is
// kept as rows, so a list's own page and its public link (which have no
// tree) still show rows.
import { describe, expect, it } from 'vitest'
import type { ThingList } from '../../src/api/contracts'
import { listInput, showsList, stateOf } from '../../src/lib/lists'
import { shownView } from '../../src/lib/view'
import { SEARCH } from './lists-support'

const saved = { ...SEARCH, view: 'rows' } as unknown as ThingList

describe('a saved view of the Things page', () => {
  it('saved as rows opens as the tree, and reads as the one shown', () => {
    const state = stateOf(saved)
    expect(state.view).toBe('tree')
    // Written into its search as the term the switcher writes for the tree.
    expect(state.q).toMatch(/ layout:tree$/)
    expect(showsList(state, saved)).toBe(true)
  })

  it('saved from the tree is kept as rows', () => {
    expect(listInput('Servers', { ...stateOf(saved), view: 'tree' }).view).toBe('rows')
    expect(listInput('Servers', { ...stateOf(saved), view: 'cards' }).view).toBe('cards')
  })

  it('shows rows wherever there is no tree, whichever was chosen last', () => {
    expect(shownView('tree')).toBe('rows')
    expect(shownView('rows', { tree: true })).toBe('tree')
    expect(shownView('table', { table: false })).toBe('rows')
    expect(shownView('cards', { tree: true })).toBe('cards')
  })
})
