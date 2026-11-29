// How a class field's stored value reads, by its type: a date in the
// account's date format, a yes/no as Yes or No, a number with its unit.
import { formatDate } from './things'

/** A yes/no field's answers as the server stores them, and as they read. */
const BOOLEAN_TEXT: Record<string, string> = { true: 'Yes', false: 'No' }

/** The Yes/No choices of a yes/no field's input, `''` for no answer. */
export const BOOLEAN_OPTIONS = [
  { value: 'true', label: 'Yes' },
  { value: 'false', label: 'No' },
] as const

/** A field's value as a page, table or card shows it: `32 GB`, `3 Feb 2026`, `Yes`. */
export function fieldValueText(
  type: string,
  value: string | null | undefined,
  unit?: string | null,
): string {
  if (value === null || value === undefined || value === '') return ''
  if (type === 'date') return formatDate(value) || value
  if (type === 'boolean') return BOOLEAN_TEXT[value] ?? value
  return unit ? `${value} ${unit}` : value
}
