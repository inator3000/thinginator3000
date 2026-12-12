<script setup lang="ts">
import { SettingsPreferencesPage } from '@inator3000/ui-kit/v2'

// Settings → Preferences (/settings/preferences): the kit's Date and time
// group. Loaded when the section opens, not with the app: a link to one of
// its rows (`/settings/preferences#time-zone`) waits for it to be drawn.
// Scanner sound is a switch on the Scan page itself (ScanSoundToggle.vue).
</script>

<template>
  <SettingsPreferencesPage />
</template>
