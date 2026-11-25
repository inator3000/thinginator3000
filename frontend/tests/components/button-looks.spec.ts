// A button's look follows the kit's rule (`Button`: `ik-button--{variant}`
// and `ik-button--{tone}` on the rendered element): at most one soft
// button in a row, whatever stands beside it quiet.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import RecoveryCode from '../../src/components/RecoveryCode.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** "variant tone" of the button labelled `label`. */
function look(label: string): string {
  const found = [...document.body.querySelectorAll<HTMLElement>('.ik-button')].find(
    (one) => one.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no ${label} button`)
  const of = (names: string[]) =>
    names.find((name) => found.classList.contains(`ik-button--${name}`))
  return `${of(['primary', 'soft', 'quiet'])} ${of(['neutral', 'danger'])}`
}

describe('the reservation code', () => {
  it('makes Copy code the soft one; Copy link beside it is quiet', () => {
    wrapper = mount(RecoveryCode, {
      props: { code: 'abcdefghjkmnpqrs', pageUrl: 'https://things.example.com/l/tok' },
      attachTo: document.body,
    })
    expect(look('Copy code')).toBe('soft neutral')
    expect(look('Copy link')).toBe('quiet neutral')
  })
})
