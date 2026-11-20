<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, useId } from 'vue'
import {
  Button,
  ComboBox,
  InlineNotice,
  Loading,
  PushNotificationsRow,
  Select,
  SettingsGroup,
  SettingsHeadParts,
  SettingsRow,
  Toggle,
  requestFailureMessage,
  usePushNotifications,
  useToast,
} from '@inator/ui-kit/v2'
import { api, transport } from '../../api/client'
import type { MaintenanceDigest } from '../../api/contracts'
import { DIGEST_FALLBACK_ZONE, digestTimes, timeZoneChoices } from '../../lib/maintenanceDigest'

// Settings → Notifications: this device's notifications and this account's
// daily maintenance digest, which arrives through them over Web Push, as one
// group of rows. The digest is off until the account turns it on; the zone is
// the browser's at that moment.
const toast = useToast()
const digest = ref<MaintenanceDigest | null>(null)
const failed = ref(false)
const saving = ref(false)
const switchId = useId()
const noteId = useId()
const push = shallowRef<ReturnType<typeof usePushNotifications> | null>(null)
const deviceOff = computed(() => push.value !== null && !push.value.subscribed.value)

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
  // The device row talks to the kit's push routes, which exist only on a server that sends.
  if (digest.value.push_available && !push.value)
    push.value = usePushNotifications({ api: transport, basePath: '/push' })
}
onMounted(load)

function browserZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || DIGEST_FALLBACK_ZONE
  } catch {
    return DIGEST_FALLBACK_ZONE
  }
}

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

function toggle(on: boolean) {
  if (on === digest.value?.enabled) return
  void save(on ? { enabled: true, time_zone: browserZone() } : { enabled: false })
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
    <template #description>What reaches you on this device, and the daily digest.</template>
  </SettingsHeadParts>
  <InlineNotice v-if="failed" tone="error">
    The notification settings could not be loaded.
    <template #actions>
      <Button size="small" @click="load">Try again</Button>
    </template>
  </InlineNotice>
  <Loading v-else-if="!digest" label="Loading the notification settings" />
  <SettingsGroup v-else title="Push notifications">
    <PushNotificationsRow v-if="push" :push="push" test />
    <SettingsRow label="Daily maintenance digest" :control-id="switchId">
      <template #description>
        <span :id="noteId">
          {{
            digest.push_available
              ? 'Once a day, a notification per workspace with what is overdue and due today. Only on a day something is due.'
              : 'This server does not send notifications.'
          }}
        </span>
      </template>
      <Toggle
        :id="switchId"
        :model-value="digest.enabled"
        :disabled="saving || !digest.push_available"
        :aria-describedby="noteId"
        @update:model-value="toggle"
      />
    </SettingsRow>
    <template v-if="digest.enabled">
      <InlineNotice v-if="deviceOff" tone="info">
        Turn on notifications on this device to get the digest here.
      </InlineNotice>
      <SettingsRow label="Digest time" description="On the clock of the time zone below.">
        <Select
          :model-value="sendAt"
          :options="times"
          :disabled="saving"
          aria-label="Digest time"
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
    </template>
  </SettingsGroup>
</template>
