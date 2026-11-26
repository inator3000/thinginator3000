// A saved search keeps its pinned columns beside its columns: read back as
// the page's pins (none for one saved before pins), saved with the rest, and
// a table pinned otherwise is no longer the search it opened as. Only the
// pins among its columns count: one the table does not show is not saved,
// not compared and not read back.
import { describe, expect, it } from 'vitest'
import type { ThingList } from '../../src/api/contracts'
import { listInput, showsList, stateOf } from '../../src/lib/lists'
import { SEARCH } from './lists-support'

const saved = {
  ...SEARCH,
  view: 'table',
  columns: ['name', 'status', 'price', 'maker'],
  pins: ['price'],
} as unknown as ThingList

describe("a saved search's pins", () => {
  it('come back with its columns, and one saved before pins has none', () => {
    expect(stateOf(saved).pins).toEqual(['price'])
    const { pins: _gone, ...before } = saved
    expect(stateOf(before as unknown as ThingList).pins).toEqual([])
  })

  it('are saved with the rest of the page', () => {
    expect(listInput('Gear', { ...stateOf(saved), pins: ['status', 'price'] }).pins).toEqual([
      'status',
      'price',
    ])
  })

  it('count in a table: other pins are another search; in rows they do not', () => {
    const state = stateOf(saved)
    expect(showsList(state, saved)).toBe(true)
    expect(showsList({ ...state, pins: ['status'] }, saved)).toBe(false)
    const rows = { ...saved, view: 'rows' } as unknown as ThingList
    const rowState = stateOf(rows)
    expect(showsList({ ...rowState, pins: ['status'] }, rows)).toBe(true)
  })

  it('are only the shown columns: a pin the columns lack is not saved, compared or read back', () => {
    const state = { ...stateOf(saved), pins: ['server.ram', 'price'] }
    expect(listInput('Gear', state).pins).toEqual(['price'])
    expect(showsList(state, saved)).toBe(true)
    const hidden = { ...saved, pins: ['server.ram', 'price'] } as unknown as ThingList
    expect(stateOf(hidden).pins).toEqual(['price'])
    const unpinned = { ...saved, pins: [] } as unknown as ThingList
    expect(showsList({ ...stateOf(unpinned), pins: ['server.ram'] }, unpinned)).toBe(true)
  })
})
