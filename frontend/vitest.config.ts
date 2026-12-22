import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

// The browser's calendar day differs from the UTC one only off UTC: east of it
// (Kyiv, UTC+2/+3) a spec at 00:30 local is still yesterday in UTC, so a
// `toISOString()` day where a local one belongs fails here, whatever the host's zone.
process.env.TZ = 'Europe/Kyiv'

export default defineConfig({
  plugins: [vue()],
  test: {
    environment: 'happy-dom',
    maxWorkers: 2,
    include: ['tests/components/**/*.spec.ts'],
    setupFiles: [
      'tests/components/setup-date-preferences.ts',
      'tests/components/setup-web-locks.ts',
    ],
    restoreMocks: true,
    server: {
      deps: {
        inline: [/@inator3000\/ui-kit/],
      },
    },
  },
})
