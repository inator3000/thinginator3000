import type { SelectOption } from '@inator/ui-kit/v2'

/** The day's half hours, `00:00` to `23:30`: when the digest may come. */
export function digestTimes(): SelectOption<string>[] {
  return Array.from({ length: 48 }, (_, i) => {
    const value = `${String(Math.floor(i / 2)).padStart(2, '0')}:${i % 2 ? '30' : '00'}`
    return { value, label: value }
  })
}
