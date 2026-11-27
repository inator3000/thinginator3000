<script setup lang="ts">
import { PreferencesPage, SettingsGroup } from '@inator/ui-kit/v2'
import ScannerSoundSetting from './settings/ScannerSoundSetting.vue'

// Preferences, a page of its own (the sidebar's Preferences): how dates and
// times are written for this account, in every browser and in what the
// server sends (the maintenance notices come on its time zone). The kit's
// Date and time group; the application's own groups go in its slot: Scan,
// with Scanner sound (kept on this device).
</script>

<template>
  <PreferencesPage>
    <SettingsGroup title="Scan">
      <ScannerSoundSetting />
    </SettingsGroup>
  </PreferencesPage>
</template>
