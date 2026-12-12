<script setup lang="ts">
import {
  NotificationPreferences,
  PushDeviceList,
  PushNotificationsRow,
  SettingsGroup,
  SettingsHeadParts,
  usePushNotifications,
} from '@inator3000/ui-kit/v2'
import { transport } from '../../api/client'

// Settings → Notifications: this device's Web Push and the account's devices,
// then the kit's NotificationPreferences: the choice of channel per event (the
// digest's Push box is the old digest switch), the time of the day's
// maintenance notices (backend-kit's daily notices; its group named
// Maintenance, with Thinginator's words), and quiet hours. Both times are on
// the account's Preferences zone: the kit names it under each and links to
// Settings → Preferences' Time zone, where it changes. The server always
// sends Web Push (its VAPID key is made at start), so the device row is
// always there.
const push = usePushNotifications({ api: transport, basePath: '/push', devices: true })

const LABELS = {
  daily: 'Maintenance',
  dailyDescription: 'Due and overdue entries, and the digest, come at this time.',
}
</script>

<template>
  <SettingsHeadParts title="Notifications">
    <template #description>What you are told about, where, and when.</template>
  </SettingsHeadParts>
  <SettingsGroup title="This device">
    <PushNotificationsRow :push="push" />
  </SettingsGroup>
  <PushDeviceList :push="push" />
  <NotificationPreferences :api="transport" :labels="LABELS" />
</template>
