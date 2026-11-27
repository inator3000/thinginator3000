// Settings → Preferences (/settings/preferences) has Scanner sound: on until it
// is turned off, in a Scan group of its own after the kit's Date and time (not
// a row under the date rows), kept on this device; Settings → Account has none.
// Scan reads it (scan-page.spec.ts: off, a scan only buzzes).
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'
import { openSettings } from './settings-support'

const misaka: User = {
  id: '019f71aa-0000-7000-8000-000000000001',
  username: 'misaka',
  email: 'misaka@example.test',
  avatar_url: null,
  locale: 'en',
  is_admin: false,
  workspaces: [],
  default_workspace_id: null,
}

/** The groups on the page named `title`. */
const groups = (title: string) =>
  [...document.body.querySelectorAll<HTMLElement>('section')].filter(
    (section) => section.querySelector('h2, h3, h4')?.textContent?.trim() === title,
  )

/** The switch a label with these words names, found as a user finds it. */
function switchNamed(words: string, scope: ParentNode): HTMLInputElement | null {
  const label = [...scope.querySelectorAll('label')].find(
    (one) => one.textContent?.trim() === words,
  )
  const control = label?.htmlFor ? document.getElementById(label.htmlFor) : null
  return control instanceof HTMLInputElement && control.getAttribute('role') === 'switch'
    ? control
    : null
}

/** Settings → Preferences, as its nav entry opens it, once its rows are drawn (it loads as it opens). */
async function openPreferences() {
  const { wrapper } = await openSettings('/settings/preferences')
  await vi.waitFor(() => expect(groups('Scan')).toHaveLength(1))
  return wrapper
}

describe('Preferences → Scan: Scanner sound', () => {
  let wrapper: { unmount(): void } | null = null

  beforeEach(() => {
    document.body.innerHTML = ''
    localStorage.clear()
    mocks.fetcher.mockReset()
    mocks.fetcher.mockImplementation(async () => Response.json([]))
    setActivePinia(createPinia())
    useAuthStore().applyUser(misaka)
    setTokensFromResponse({ access_token: 'this-tab-access-token' })
  })
  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
  })

  it('is on at first, in a Scan group of its own after Date and time', async () => {
    wrapper = await openPreferences()
    const scan = groups('Scan')
    expect(scan).toHaveLength(1)
    const sound = switchNamed('Scanner sound', scan[0]!)
    expect(sound, 'a Scanner sound switch').toBeTruthy()
    expect(sound!.checked).toBe(true)
    const dateTime = groups('Date and time')
    expect(dateTime).toHaveLength(1)
    expect(dateTime[0]!.textContent).toContain('Date format')
    expect(dateTime[0]!.textContent).not.toContain('Scanner sound')
    expect(
      dateTime[0]!.compareDocumentPosition(scan[0]!) & Node.DOCUMENT_POSITION_FOLLOWING,
      'Scan comes after Date and time',
    ).toBeTruthy()
  })

  it('turned off, it stays off on this device, the next time Preferences opens', async () => {
    wrapper = await openPreferences()
    switchNamed('Scanner sound', groups('Scan')[0]!)!.click()
    await flushPromises()
    expect(localStorage.getItem('thinginator.scan.sound')).toBe('off')
    wrapper.unmount()
    document.body.innerHTML = ''
    wrapper = await openPreferences()
    const sound = switchNamed('Scanner sound', groups('Scan')[0]!)!
    expect(sound.checked).toBe(false)
    sound.click()
    await flushPromises()
    expect(localStorage.getItem('thinginator.scan.sound')).not.toBe('off')
  })

  it('is not in Settings → Account, so it is in one place', async () => {
    ;({ wrapper } = await openSettings('/settings/account'))
    expect(document.body.textContent).toContain('Password')
    expect(document.body.textContent).not.toContain('Scanner sound')
  })
})
