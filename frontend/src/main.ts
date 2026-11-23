import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { registerPushServiceWorker } from '@inator/ui-kit/v2'
import { listenForSaveShortcut } from './lib/saveShortcut'
import { router } from './router'
import App from './App.vue'
import './styles/tailwind.css'
import './styles/modals.css'
import './styles/query-colors.css'

createApp(App).use(createPinia()).use(router).mount('#app')
// Ctrl+S / ⌘S never saves the page from inside a dialog, one with no Save included.
listenForSaveShortcut()
// A click on a maintenance digest opens its page in whichever tab is open;
// the router switches to the workspace its link names. A browser that refuses
// the worker (a private window, blocked storage) only gets no notifications;
// Settings → Notifications registers again and says why when it is asked.
registerPushServiceWorker({ navigate: (path) => router.push(path) }).catch(() => undefined)
