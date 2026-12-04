// The Things page's tree, from the top: only the Things that lead to a
// match, each once, the matches in them; a chain of single Things on the way
// folds into one row.
import { describe, expect, it } from 'vitest'
import type { ThingListItem } from '../../src/api/contracts'
import { foldedChain, treeForest } from '../../src/lib/thingTree'

const place = (id: string) => ({ id, name: id })
const ref = (id: string) => ({ id, name: id })
function match(id: string, path: { id: string; name: string }[]) {
  return {
    id,
    name: id,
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

  it('shows every Thing between the top and a match as a node of its own', () => {
    const tub = match('tub', [place('home'), ref('tray')])
    const { nodes } = treeForest([tub])
    expect(nodes.get('home')?.branch).toEqual(['tray'])
    expect(nodes.get('tray')).toMatchObject({ match: false, branch: ['tub'] })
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

  it('does not fold into a matched Thing; any Thing on the way folds', () => {
    const shelfMatch = { ...match('shelf', [place('unit'), place('aisle')]) }
    expect(foldedChain(treeForest([shelfMatch]).nodes, 'unit', none)).toEqual(['unit', 'aisle'])
    const inServer = match('disk', [place('room'), ref('server'), place('caddy')])
    expect(foldedChain(treeForest([inServer]).nodes, 'room', none)).toEqual([
      'room',
      'server',
      'caddy',
    ])
  })
})
