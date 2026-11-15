// A bulk action over more Things than a request takes (200) goes in turns,
// and the toast's words say how it went, Thing by Thing: a turn the server
// refuses whole fails its Things and every one after it, so nothing is said
// done that was not.
import { describe, expect, it, vi } from 'vitest'
import { inTurns, reportText, reportTone } from '../../src/lib/bulk'

const ids = (count: number) => Array.from({ length: count }, (_, n) => `t${n}`)
const allDone = (turn: string[]) =>
  Promise.resolve({
    done: turn.length,
    unchanged: 0,
    failed: 0,
    results: turn.map((id) => ({ id, outcome: 'done' as const, code: null, message: null })),
  })

describe('bulk turns', () => {
  it('sends at most 200 Things a request, in the order picked', async () => {
    const send = vi.fn(allDone)
    const report = await inTurns(ids(450), send, 'failed')
    expect(send.mock.calls.map(([turn]) => turn.length)).toEqual([200, 200, 50])
    expect(send.mock.calls[1][0][0]).toBe('t200')
    expect(report.done).toHaveLength(450)
    expect(report.failed).toEqual([])
  })

  it('a turn refused whole fails it and the turns after it, which are not sent', async () => {
    const send = vi
      .fn()
      .mockImplementationOnce(allDone)
      .mockRejectedValueOnce(new Error('Workspace role does not permit this operation'))
    const report = await inTurns(ids(450), send, 'It could not be moved')
    expect(send).toHaveBeenCalledTimes(2)
    expect(report.done).toHaveLength(200)
    expect(report.failed).toHaveLength(250)
    expect(report.failed[0]).toEqual({
      id: 't200',
      message: expect.stringContaining('Workspace role does not permit this operation'),
    })
    expect(reportTone(report)).toBe('warning')
  })
})

describe('what the toast says', () => {
  const names = new Map([
    ['a', 'Amp'],
    ['b', 'Box'],
    ['c', 'Cable'],
    ['d', 'Drone'],
    ['e', 'Eel'],
  ])
  it('names three failures with their reasons and counts the rest', () => {
    const report = {
      done: ['a'],
      unchanged: [],
      failed: ['b', 'c', 'd', 'e'].map((id) => ({ id, message: 'Thing not found' })),
    }
    expect(reportText(report, 'Moved', names, { where: ' to Garage' })).toBe(
      'Moved 1 of 5 things to Garage; 4 failed: “Box”: Thing not found; “Cable”: Thing not found; “Drone”: Thing not found; and 1 more',
    )
  })
  it('none done says none, in the error tone', () => {
    const report = { done: [], unchanged: [], failed: [{ id: 'a', message: 'Thing not found' }] }
    expect(reportText(report, 'Deleted', names)).toBe(
      'Deleted none of 1 thing; 1 failed: “Amp”: Thing not found',
    )
    expect(reportTone(report)).toBe('error')
  })
})
