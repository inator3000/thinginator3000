// The specs' dates are written one way whatever the runner's locale, as its
// zone is pinned in vitest.config.ts: the page's preference (ui-kit's
// Settings → Account → Preferences) is `24 Oct 2026` and 24h. Auto would
// follow the runner's locale (Oct 24, 2026 and 3:05 PM in en-US). Set in
// memory, so a spec that clears localStorage keeps it.
import { useDateTimePreferences } from '@inator3000/ui-kit/v2'

const { date, time } = useDateTimePreferences()
date.value = 'named'
time.value = '24h'
