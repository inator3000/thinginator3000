import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath, URL } from 'node:url'
import { inatorBundleBudget, inatorPushServiceWorker } from '@inator3000/ui-kit/vite'
import tooling from '../.ci/frontend-tooling.json'
import { thirdPartyNotices } from './thirdPartyNotices.ts'

// The shared ui-kit is intentionally one cached application-shell chunk; the
// limit is the ci-kit bundle budget's, read from the one place it is written.
const MAX_JS_CHUNK_BYTES = tooling.bundle_budget.budgets.largest_initial_chunk_bytes

function initialGroup(name: string, test: RegExp, priority: number) {
  return {
    name,
    test,
    priority,
    tags: ['$initial' as const],
    includeDependenciesRecursively: false,
  }
}

export default defineConfig({
  plugins: [
    vue(),
    tailwindcss(),
    inatorBundleBudget(tooling),
    thirdPartyNotices(),
    inatorPushServiceWorker({ icon: '/icon-192.png', defaultUrl: '/maintenance' }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '0.0.0.0',
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    manifest: true,
    chunkSizeWarningLimit: MAX_JS_CHUNK_BYTES / 1000,
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            // ui-kit ships a module per file: the kit modules the first page
            // loads statically go into one chunk; what only a lazy view uses
            // stays with that view. The kit stylesheet stays in the entry's
            // one CSS file.
            initialGroup(
              'ui-kit-shell',
              /node_modules[\\/]@inator3000[\\/]ui-kit[\\/](?!.*\.css$)/,
              60,
            ),
            // The kit's code field (CodeMirror and what it needs) and the
            // YAML reader its data-format loads (js-yaml) are a chunk of their
            // own, loaded when a dialog shows a definition as text or an
            // export writes one; in `vendor` they would be in the first load
            // of every page.
            {
              name: 'codemirror',
              test: /node_modules[\\/](@codemirror|@lezer|@marijn|style-mod|crelt|w3c-keyname|js-yaml|argparse)[\\/]/,
              priority: 20,
            },
            // The Niimbot printer's library (niimbluelib and what it needs) is
            // a chunk of its own, loaded when Print on Niimbot first opens.
            // Its own dynamic imports need the app's preload helper, which
            // stays where the first page has it.
            {
              name: 'niimbot',
              test: /node_modules[\\/](@mmote|@capacitor|@capacitor-community|async-mutex|crc-32|eventemitter3|tslib)[\\/]/,
              priority: 20,
              includeDependenciesRecursively: false,
            },
            // The UI kit stays out of `vendor`: grouped there, every kit
            // component a lazy view imports would join the initial load.
            {
              name: 'vendor',
              test: /node_modules[\\/](?!@inator3000[\\/]ui-kit[\\/])/,
              priority: 10,
            },
          ],
        },
      },
    },
  },
})
