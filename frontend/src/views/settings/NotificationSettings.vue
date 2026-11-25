<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import {
  Button,
  ComboBox,
  InlineNotice,
  Loading,
  NotificationPreferences,
  PushDeviceList,
  PushNotificationsRow,
  Select,
  SettingsGroup,
  SettingsHeadParts,
  SettingsRow,
  requestFailureMessage,
  usePushNotifications,
  useToast,
} from '@inator/ui-kit/v2'
import { api, transport } from '../../api/client'
import type { MaintenanceDigest } from '../../api/contracts'
import { digestTimes, timeZoneChoices } from '../../lib/maintenanceDigest'

// Settings → Notifications: this device's Web Push, the account's choice of
// channel per event (the kit's NotificationPreferences; the digest's Push box
// is the old digest switch), its quiet hours, and when the day's maintenance
// notices come, on which zone.
const toast = useToast()
const digest = ref<MaintenanceDigest | null>(null)
const failed = ref(false)
const saving = ref(false)
const push = shallowRef<ReturnType<typeof usePushNotifications> | null>(null)

const times = digestTimes()
const zones = computed(() => timeZoneChoices(digest.value?.time_zone))
const sendAt = computed(() => digest.value?.send_at.slice(0, 5) ?? '09:00')

async function load() {
  failed.value = false
  try {
    digest.value = await api.maintenanceDigest()
  } catch {
    failed.value = true
    return
  }
  // The device row talks to the kit's push routes. The server mounts them always and reports
  // `push_available` true; the guard stays only while the API still carries that flag.
  if (digest.value.push_available && !push.value)
    push.value = usePushNotifications({ api: transport, basePath: '/push', devices: true })
}
onMounted(load)

async function save(change: Partial<Pick<MaintenanceDigest, 'enabled' | 'send_at' | 'time_zone'>>) {
  const current = digest.value
  if (!current || saving.value) return
  const body = {
    enabled: change.enabled ?? current.enabled,
    send_at: change.send_at ?? sendAt.value,
    time_zone: change.time_zone ?? current.time_zone,
  }
  saving.value = true
  try {
    digest.value = await api.saveMaintenanceDigest(body)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The maintenance digest could not be saved'))
  } finally {
    saving.value = false
  }
}

// A choice saved in the preferences may be the digest's push: read the
// switch again, so a later time or zone change does not write it back.
async function refreshDigest() {
  try {
    digest.value = await api.maintenanceDigest()
  } catch {
    // The next save reads it again.
  }
}

function pickTime(value: string | null) {
  if (value && value !== sendAt.value) void save({ send_at: value })
}

function pickZone(value: string | string[] | null) {
  if (typeof value === 'string' && value !== digest.value?.time_zone)
    void save({ time_zone: value })
}
</script>

<template>
  <SettingsHeadParts title="Notifications">
    <template #description>What you are told about, where, and when.</template>
  </SettingsHeadParts>
  <InlineNotice v-if="failed" tone="error">
    The notification settings could not be loaded.
    <template #actions>
      <Button size="small" @click="load">Try again</Button>
    </template>
  </InlineNotice>
  <Loading v-else-if="!digest" label="Loading the notification settings" />
  <template v-else>
    <SettingsGroup title="This device">
      <PushNotificationsRow v-if="push" :push="push" test />
      <SettingsRow
        v-else
        label="Push notifications"
        description="This server does not send notifications."
      />
    </SettingsGroup>
    <PushDeviceList v-if="push" :push="push" />
    <NotificationPreferences :api="transport" @saved="refreshDigest" />
    <SettingsGroup title="Maintenance">
      <SettingsRow
        label="Time of the day's notices"
        description="Due and overdue entries, and the digest, come at this time on the zone below."
      >
        <Select
          :model-value="sendAt"
          :options="times"
          :disabled="saving"
          aria-label="Time of the day's notices"
          @update:model-value="pickTime"
        />
      </SettingsRow>
      <SettingsRow label="Time zone">
        <ComboBox
          :model-value="digest.time_zone"
          :options="zones"
          :disabled="saving"
          aria-label="Time zone"
          @update:model-value="pickZone"
        />
      </SettingsRow>
    </SettingsGroup>
  </template>
</template>
