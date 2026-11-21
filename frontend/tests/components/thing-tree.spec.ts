// The Things page's tree, from the top: only the places (and Things) that
// lead to a match, each once, the matches in them; with all places, every
// place; a chain of single places folds into one row.
import { describe, expect, it } from 'vitest'
import type { ThingListItem } from '../../src/api/contracts'
import { foldedChain, treeForest } from '../../src/lib/thingTree'

const place = (id: string) => ({ id, name: id, is_place: true })
const ref = (id: string) => ({ id, name: id, is_place: false })
function match(id: string, path: { id: string; name: string; is_place: boolean }[]) {
  return {
    id,
    name: id,
    is_place: false,
    path,
    parent_id: path.at(-1)?.id ?? null,
  } as ThingListItem
}
// Home › Rack › chassis › blade › ram; Home › Closet › pve; loose (in nothing).
const chassis = match('chassis', [place('home'), place('rack')])
const blade = match('blade', [place('home'), place('rack'), ref('chassis')])
const ram = match('ram', [place('home'), place('rack'), ref('chassis'), ref('blade')])
const pve = match('pve', [place('home'), place('closet')])
const loose = match('loose', [])
const all = [blade, chassis, loose, pve, ram]

describe('treeForest', () => {
  it('roots are the top-level places that lead to a match, each branch once', () => {
    const { roots, nodes } = treeForest(all)
    expect(roots).toEqual(['home', 'loose'])
    expect(nodes.get('home')?.branch).toEqual(['rack', 'closet'])
    expect(nodes.get('rack')?.branch).toEqual(['chassis'])
    expect(nodes.get('home')?.match).toBe(false)
  })

  it('nests a match inside a match under it, never again as a root', () => {
    const { roots, nodes } = treeForest(all)
    expect(nodes.get('chassis')).toMatchObject({ match: true, branch: ['blade'] })
    expect(nodes.get('blade')).toMatchObject({ match: true, branch: ['ram'] })
    expect(roots).not.toContain('blade')
    expect([...nodes.values()].filter((one) => one.branch.includes('ram'))).toHaveLength(1)
  })

  it('shows a Thing between a place and a match as a node of its own', () => {
    const tub = match('tub', [place('home'), ref('tray')])
    const { nodes } = treeForest([tub])
    expect(nodes.get('home')?.branch).toEqual(['tray'])
    expect(nodes.get('tray')).toMatchObject({ isPlace: false, match: false, branch: ['tub'] })
  })

  it('with all places: empty places too, the matches hung in them', () => {
    const places = [
      { id: 'home', name: 'home', path: [] },
      { id: 'rack', name: 'rack', path: [place('home')] },
      { id: 'closet', name: 'closet', path: [place('home')] },
      { id: 'shelf', name: 'shelf', path: [place('home')] },
      { id: 'garage', name: 'garage', path: [] },
    ]
    const { roots, nodes } = treeForest([chassis, loose], places)
    expect(roots).toEqual(['home', 'garage', 'loose'])
    expect(nodes.get('home')?.branch).toEqual(['rack', 'closet', 'shelf'])
    expect(nodes.get('rack')?.branch).toEqual(['chassis'])
    expect(nodes.get('garage')).toMatchObject({ isPlace: true, match: false, branch: [] })
  })

  it('with all places: a place in a Thing hangs in that Thing, with no match there too', () => {
    // Garage › Cabinet (not a place) › Shelf: Shelf is in Cabinet, not in Garage.
    const places = [
      { id: 'garage', name: 'garage', path: [] },
      { id: 'shelf', name: 'shelf', path: [place('garage'), ref('cabinet')] },
    ]
    for (const found of [[], [match('tool', [place('garage'), ref('cabinet')])]]) {
      const { roots, nodes } = treeForest(found, places)
      expect(roots).toEqual(['garage'])
      expect(nodes.get('garage')?.branch).toEqual(['cabinet'])
      expect(nodes.get('cabinet')).toMatchObject({ isPlace: false, match: false })
      expect(nodes.get('cabinet')?.branch[0]).toBe('shelf')
    }
  })
})

describe('foldedChain', () => {
  // unit › aisle › shelf › box › server; home holds two, so it stays a row.
  const server = match('server', [place('unit'), place('aisle'), place('shelf'), place('box')])
  const { nodes } = treeForest([server, pve, chassis])
  const none = () => false

  it('folds places with one place child into one row, down to the one holding the match', () => {
    expect(foldedChain(nodes, 'unit', none)).toEqual(['unit', 'aisle', 'shelf', 'box'])
  })

  it('does not fold a place holding several, nor into a match', () => {
    expect(foldedChain(nodes, 'home', none)).toEqual(['home'])
    expect(foldedChain(nodes, 'rack', none)).toEqual(['rack'])
  })

  it('stops at a place kept apart (unfolded by hand, or its whole contents asked for)', () => {
    expect(foldedChain(nodes, 'unit', (id) => id === 'shelf')).toEqual(['unit', 'aisle', 'shelf'])
    expect(foldedChain(nodes, 'unit', (id) => id === 'unit')).toEqual(['unit'])
  })

  it('does not fold a matched place, nor into a Thing that is not a place', () => {
    const shelfMatch = { ...match('shelf', [place('unit'), place('aisle')]), is_place: true }
    expect(foldedChain(treeForest([shelfMatch]).nodes, 'unit', none)).toEqual(['unit', 'aisle'])
    const inServer = match('disk', [place('room'), ref('server'), place('caddy')])
    expect(foldedChain(treeForest([inServer]).nodes, 'room', none)).toEqual(['room'])
  })
})
