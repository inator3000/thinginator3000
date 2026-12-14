import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import { playwright } from '@vitest/browser-playwright'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitest/config'

// A screen at Windows' 125% (and 150% browser zoom on it) is a Chromium
// started at that scale: `deviceScaleFactor` only emulates the ratio and lays
// out as at 1, where a fraction of a pixel a font's rounding adds never shows.
// The maintenance dialog's and the query box's specs, which say what must not
// move by a pixel, run there too.
const scaled = (scale: number) => ({
  browser: 'chromium' as const,
  name: `chromium@${scale}`,
  include: [
    'tests/browser/maintenance-state-layout.spec.ts',
    'tests/browser/scan-page.spec.ts',
    'tests/browser/things-query-box.spec.ts',
    'tests/browser/things-table-lead.spec.ts',
  ],
  provider: playwright({ launchOptions: { args: [`--force-device-scale-factor=${scale}`] } }),
})

// A phone: a touch screen with no pointer that hovers (`(hover: none)`), for
// the specs that say what a finger leaves behind. They run on the plain
// Chromium too, where they check the mouse's side. One spec file at a time:
// the files' frames stand on one another in the runner's page, and a touch
// sent to the screen (CDP's, by its coordinates) lands in the top one.
const touch = {
  browser: 'chromium' as const,
  name: 'chromium-touch',
  include: ['tests/browser/touch-*.spec.ts', 'tests/browser/things-table-lead.spec.ts'],
  provider: playwright({ contextOptions: { hasTouch: true, isMobile: true } }),
  fileParallelism: false,
}

// A desktop's LCD: Chromium draws text subpixel (fontconfig's RGB stripes),
// where headless it draws greyscale and a layer that loses subpixel text
// looks no different. For the spec that says the shell's text is drawn the
// same on every page; the other instances leave it out.
const LCD_SPECS = ['tests/browser/shell-sidebar-text.spec.ts']
const lcd = {
  browser: 'chromium' as const,
  name: 'chromium-lcd',
  include: LCD_SPECS,
  exclude: ['**/node_modules/**'],
  provider: playwright({
    launchOptions: {
      env: {
        ...process.env,
        FONTCONFIG_FILE: fileURLToPath(
          new URL('./tests/browser/subpixel-fonts.conf', import.meta.url),
        ),
      },
    },
  }),
}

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
    exclude: LCD_SPECS,
    restoreMocks: true,
    browser: {
      enabled: true,
      headless: true,
      provider: playwright(),
      instances: [{ browser: 'chromium' }, scaled(1.25), scaled(1.875), touch, lcd],
      viewport: { width: 800, height: 600 },
      screenshotFailures: false,
    },
  },
})
