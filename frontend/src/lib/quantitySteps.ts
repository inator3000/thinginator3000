// A counted Thing's − and + in a list (the Things table, a rule's rows): the
// row shows the new count at once and the server is told, one request at a
// time for each Thing; presses made meanwhile send their latest count once it
// answers, so the last count pressed is the one saved. A refusal puts back
// the last count the server answered and says why, naming the Thing.
//
// The count shown is kept here (`count`), not only on the row: a list's rows
// are often not deeply reactive. A row read again (a new object) shows its own.
import { reactive, toRaw } from 'vue'
import { useToast } from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import { saveFailureMessage } from './saveFailure'

/** What a stepped row holds. */
export interface Stepped {
  id: string
  name: string
  quantity: number
}

export function useQuantitySteps() {
  const toast = useToast()
  // The count each stepped row shows, with the row it is for.
  const shown = reactive(new Map<string, { row: Stepped; quantity: number }>())
  const wanted = new Map<string, number>()
  const sending = new Set<string>()
  // The last count the server holds.
  const known = new Map<string, number>()

  function count(row: Stepped): number {
    const entry = shown.get(row.id)
    return entry && toRaw(entry.row) === toRaw(row) ? entry.quantity : row.quantity
  }

  function show(row: Stepped, quantity: number) {
    shown.set(row.id, { row: toRaw(row), quantity })
  }

  function step(row: Stepped, next: number) {
    if (next < 0 || !Number.isInteger(next)) return
    if (!sending.has(row.id)) known.set(row.id, count(row))
    show(row, next)
    wanted.set(row.id, next)
    if (!sending.has(row.id)) void send(row)
  }

  async function send(row: Stepped) {
    const id = row.id
    sending.add(id)
    try {
      while (wanted.has(id)) {
        const next = wanted.get(id) as number
        wanted.delete(id)
        const saved = await api.updateThing(id, { quantity: next })
        known.set(id, saved.quantity)
        if (!wanted.has(id)) show(row, saved.quantity)
      }
    } catch (error) {
      wanted.delete(id)
      const back = known.get(id)
      if (back !== undefined) show(row, back)
      const message = saveFailureMessage(error, 'The quantity could not be changed')
      toast.error(`${row.name}: ${message}`)
    } finally {
      sending.delete(id)
      if (wanted.has(id)) void send(row)
    }
  }

  return { count, step }
}
