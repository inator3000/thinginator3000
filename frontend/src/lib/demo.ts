import { computed, ref } from 'vue'
import { api } from '../api/client'
import type { DemoInfo } from '../api/contracts'

// A public demo (THING_DEMO=1 on the server, docs/demo.md). The
// server refuses uploads and the shared account's own settings; the app only
// says so before anyone tries. Off (and nothing shown) until GET /demo says on.
export const demo = ref<DemoInfo | null>(null)
export const isDemo = computed(() => demo.value?.enabled === true)

// The words beside each control the demo turns off.
export const DEMO_UPLOADS_OFF = 'Uploads are off in the demo.'
export const DEMO_ACCOUNT_OFF =
  "The demo's account is shared: its password, email, picture and sign-ins can't be changed."
export const DEMO_LINKS_OFF =
  "Public links can't be made or changed in the demo; its Wishlist has one to try."

// The shared account takes no sign-in while the reset loads the seed (about
// a minute each time; until the next reset after a load that failed).
export const DEMO_RESETTING = 'The demo is being reset; try again in a minute.'

// Credited wherever the demo shows its seed (docs/demo.md), with
// the terms each is used under: the devices' data, and their pictures,
// fetched on the demo's host (backend/scripts/demo/NOTICE).
export const DEMO_CREDITS = [
  {
    what: 'Device data',
    label: 'zigbee-herdsman-converters (MIT)',
    short: 'data (MIT)',
    url: 'https://github.com/Koenkk/zigbee-herdsman-converters',
  },
  {
    what: 'device pictures',
    label: 'zigbee2mqtt.io (GPL-3.0)',
    short: 'pictures (GPL-3.0)',
    url: 'https://www.zigbee2mqtt.io/supported-devices/',
  },
] as const

let loading: Promise<void> | null = null

/** Reads GET /demo once; an instance that cannot answer is not a demo. */
export function loadDemo(): Promise<void> {
  loading ??= api
    .demo()
    .then((info) => {
      demo.value = info
    })
    .catch(() => {
      demo.value = null
    })
  return loading
}

/** The next reset after `now`: every `minutes` from midnight UTC, as the server counts. */
export function nextReset(now: Date, minutes: number): Date {
  const step = minutes * 60_000
  const midnight = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())
  return new Date(midnight + (Math.floor((now.getTime() - midnight) / step) + 1) * step)
}

const clock = (at: Date) => at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

/** "Demo · resets hourly · next at 15:00": the line above the account (AppScaffold `#notice`). */
export function demoNoticeText(
  info: DemoInfo,
  now: Date,
  timeOf: (at: Date) => string = clock,
): string {
  const minutes = info.reset_minutes ?? 60
  const every =
    minutes === 60
      ? 'hourly'
      : minutes % 60 === 0
        ? `every ${minutes / 60} hours`
        : `every ${minutes} minutes`
  return `Demo · resets ${every} · next at ${timeOf(nextReset(now, minutes))}`
}

/** "Demo — data resets every hour; don't enter anything private. Next reset at 15:00." */
export function demoBannerText(
  info: DemoInfo,
  now: Date,
  timeOf: (at: Date) => string = clock,
): string {
  const minutes = info.reset_minutes ?? 60
  const every =
    minutes === 60
      ? 'every hour'
      : minutes % 60 === 0
        ? `every ${minutes / 60} hours`
        : `every ${minutes} minutes`
  return `Demo — data resets ${every}; don't enter anything private. Next reset at ${timeOf(nextReset(now, minutes))}.`
}
