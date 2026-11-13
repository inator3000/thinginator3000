import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import { playwright } from '@vitest/browser-playwright'
import { defineConfig } from 'vitest/config'

// What happy-dom cannot answer: how a component is painted. These specs run
// in Chromium with the kit's stylesheet and the components' own styles, so
// they can look at the pixels (a photo shown whole, the surface behind a
// transparent one). CI runs them as `npm run test:e2e` (`node.run_browser_tests`).
export default defineConfig({
  // Tailwind builds the app's theme (its brand colour and the rest) for a spec
  // that imports the app's stylesheet.
  plugins: [vue(), tailwindcss()],
  test: {
    include: ['tests/browser/**/*.spec.ts'],
    restoreMocks: true,
    browser: {
      enabled: true,
      headless: true,
      provider: playwright(),
      instances: [{ browser: 'chromium' }],
      viewport: { width: 800, height: 600 },
      screenshotFailures: false,
    },
  },
})
