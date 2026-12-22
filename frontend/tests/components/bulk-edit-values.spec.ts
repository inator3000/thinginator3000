// "Edit N things" takes the values the Thing form takes.
import { expect, it } from 'vitest'
import { editOf, emptyForm, formProblem, quantityProblem } from '../../src/lib/bulkEdit'

const typed = (column: 'price' | 'quantity' | 'vendor', value: string) => {
  const form = emptyForm(null)
  form.columns[column] = { mode: 'set', value }
  return form
}
it('sends a decimal comma as a point, in the price alone', () => {
  expect(editOf(typed('price', ' 149,99 ')).set).toEqual({ price: '149.99' })
  expect(editOf(typed('vendor', 'Smith, Sons')).set).toEqual({ vendor: 'Smith, Sons' })
})
it('takes 0 (out of stock) as a quantity', () => {
  const none = typed('quantity', '0')
  expect(formProblem(none)).toBeNull()
  expect(editOf(none).set).toEqual({ quantity: 0 })
  expect(quantityProblem('-1')).toBe('A whole number from 0 to 1,000,000')
  expect(quantityProblem('1000001')).not.toBeNull()
})
