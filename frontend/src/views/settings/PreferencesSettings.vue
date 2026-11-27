<script setup lang="ts">
import { SettingsGroup, SettingsPreferencesPage } from '@inator/ui-kit/v2'
import ScannerSoundSetting from './ScannerSoundSetting.vue'

// Settings → Preferences (/settings/preferences): the kit's Date and time
// group, then Scan with Scanner sound (kept on this device). Loaded when the
// section opens, not with the app: a link to one of its rows
// (`/settings/preferences#time-zone`) waits for it to be drawn.
</script>

<template>
  <SettingsPreferencesPage>
    <SettingsGroup title="Scan">
      <ScannerSoundSetting />
    </SettingsGroup>
  </SettingsPreferencesPage>
</template>
