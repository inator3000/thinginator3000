// Settings → Account → Preferences has Scanner sound: on until it is turned
// off, a row of the kit's Preferences group (not a second group of that
// name), kept on this device. Scan reads it (scan-page.spec.ts: off, a scan
// only buzzes).
import { flushPromises, type mount } from '@vue/test-utils'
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

/** The groups of Settings → Account named `title`. */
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

describe('Settings → Account → Preferences: Scanner sound', () => {
  let wrapper: ReturnType<typeof mount> | null = null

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

  it('is on at first, in the one Preferences group with the date rows', async () => {
    ;({ wrapper } = await openSettings('/settings/account'))
    const preferences = groups('Preferences')
    expect(preferences).toHaveLength(1)
    expect(preferences[0]!.textContent).toContain('Date format')
    const sound = switchNamed('Scanner sound', preferences[0]!)
    expect(sound, 'a Scanner sound switch').toBeTruthy()
    expect(sound!.checked).toBe(true)
  })

  it('turned off, it stays off on this device, the next time Settings opens', async () => {
    ;({ wrapper } = await openSettings('/settings/account'))
    switchNamed('Scanner sound', groups('Preferences')[0]!)!.click()
    await flushPromises()
    expect(localStorage.getItem('thinginator.scan.sound')).toBe('off')
    wrapper!.unmount()
    document.body.innerHTML = ''
    ;({ wrapper } = await openSettings('/settings/account'))
    const sound = switchNamed('Scanner sound', groups('Preferences')[0]!)!
    expect(sound.checked).toBe(false)
    sound.click()
    await flushPromises()
    expect(localStorage.getItem('thinginator.scan.sound')).not.toBe('off')
  })
})
