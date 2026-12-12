<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button, Icon, icons, InlineNotice, useToast } from '@inator3000/ui-kit/v2'
import { useNiimbotSettings } from '../lib/niimbot/settings'
import {
  bluetoothSupported,
  connectNiimbot,
  disconnectNiimbot,
  niimbot,
  niimbotErrorMessage,
  preloadNiimbot,
} from '../lib/niimbot/session'
import NiimbotSettingsModal from './NiimbotSettingsModal.vue'
import NiimbotTestLabel from './NiimbotTestLabel.vue'

// The Niimbot the labels go to, at the top of the Labels page's print card:
// which printer this tab is connected to over Web Bluetooth (its model and
// its own name), what it says of its battery, roll and cover, and its
// Connect or Disconnect; Test label shows the calibration label for the
// size chosen and prints it. A browser without Web Bluetooth says so here.
defineProps<{
  /** Printing: Disconnect and Test label wait. */
  busy?: boolean
}>()
const toast = useToast()
const supported = bluetoothSupported()
if (supported) preloadNiimbot()

const connecting = computed(() => niimbot.connection === 'connecting')
const connected = computed(() => niimbot.connection === 'connected')
const title = computed(() => {
  if (connecting.value) return 'Connecting…'
  if (!connected.value) return 'No printer connected'
  return niimbot.deviceName || niimbot.model || 'Niimbot'
})
/** The title is its own name (D11_H-…), so the line under it says what it says of itself. */
const facts = computed(() => {
  if (!connected.value) return []
  const said: { text: string; warning?: boolean }[] = []
  if (niimbot.battery !== null) said.push({ text: `Battery ${niimbot.battery}%` })
  if (niimbot.paperInserted === false) said.push({ text: 'No labels in it', warning: true })
  else if (niimbot.labelsLeft !== null && niimbot.labelsTotal !== null)
    said.push({ text: `${niimbot.labelsLeft}/${niimbot.labelsTotal} labels` })
  if (niimbot.lidClosed === false) said.push({ text: 'Cover open', warning: true })
  return said
})

async function connect() {
  try {
    await connectNiimbot()
  } catch (error) {
    const message = niimbotErrorMessage(error)
    if (message) toast.error(message)
  }
}
function disconnect() {
  void disconnectNiimbot()
}
const testing = ref(false)
const setting = ref(false)
const { settings, size } = useNiimbotSettings()
/** The labels and density, on the settings button's tooltip. */
const settingsTitle = computed(
  () =>
    `Printer settings: ${size.value.along} × ${size.value.across} mm, density ${settings.density}`,
)
const factsLine = computed(() => facts.value.map((one) => one.text).join(' · '))
</script>

<template>
  <InlineNotice
    v-if="!supported"
    tone="warning"
    title="This browser cannot reach a Niimbot"
    data-testid="niimbot-unsupported"
  >
    Printing to a Niimbot needs Web Bluetooth: Chrome or Edge on a computer or an Android phone,
    over https. Not on an iPhone or iPad, nor in Firefox or Safari: print on Sheets &amp; PDF
    instead.
  </InlineNotice>
  <section v-else class="t-printer" aria-label="Printer" data-testid="niimbot-printer">
    <span class="t-printer__dot" :class="{ 't-printer__dot--on': connected }" aria-hidden="true" />
    <strong class="t-printer__name" role="status" :title="title">{{ title }}</strong>
    <div class="t-printer__actions">
      <Button
        v-if="connected"
        variant="ghost"
        size="small"
        shape="round"
        icon-only
        :disabled="busy"
        aria-label="Test label"
        title="Test label"
        @click="testing = true"
      >
        <template #icon>
          <Icon :size="14"><icons.tag /></Icon>
        </template>
      </Button>
      <Button
        v-if="connected"
        variant="ghost"
        size="small"
        shape="round"
        icon-only
        :disabled="busy"
        aria-label="Printer settings"
        :title="settingsTitle"
        @click="setting = true"
      >
        <template #icon>
          <Icon :size="14"><icons.settings /></Icon>
        </template>
      </Button>
      <Button
        v-if="connected"
        variant="ghost"
        size="small"
        shape="round"
        icon-only
        :disabled="busy"
        aria-label="Disconnect"
        title="Disconnect"
        @click="disconnect"
      >
        <template #icon>
          <Icon :size="14"><icons.power /></Icon>
        </template>
      </Button>
      <Button
        v-else
        size="small"
        variant="primary"
        :loading="connecting"
        :disabled="connecting"
        @click="connect"
      >
        Connect
      </Button>
    </div>
    <span v-if="connected" class="t-printer__line" :title="factsLine">
      <span
        v-for="one in facts"
        :key="one.text"
        :class="{ 't-printer__fact--warning': one.warning }"
        >{{
          one.text
        }}</span
      >
    </span>
    <span v-else-if="connecting" class="t-printer__line">
      Pick it in the browser's list (<code>D11_H-…</code>)
    </span>
    <span v-else class="t-printer__line">Turn it on and close the NIIMBOT app</span>
    <NiimbotTestLabel v-model:show="testing" />
    <NiimbotSettingsModal v-model:show="setting" />
  </section>
</template>

<style scoped>
/* One shape in every state: the name and one line under it (what it says,
   or what to do) on the left, the buttons on the right, centred on both
   lines, so the card keeps its height while it connects and once it has. */
.t-printer {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  grid-template-rows: 28px 18px;
  align-items: center;
  column-gap: 10px;
  row-gap: 2px;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
}
.t-printer__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-text-muted);
  opacity: 0.5;
}
.t-printer__dot--on {
  background: var(--color-success, var(--ik-tone-success-fallback));
  opacity: 1;
}
.t-printer__name {
  overflow: hidden;
  color: var(--color-text-strong);
  font-size: 14px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-printer__actions {
  display: flex;
  grid-column: 3;
  grid-row: 1 / 3;
  gap: 6px;
}
.t-printer__line {
  grid-column: 2;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 18px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-printer__line > span + span::before {
  content: ' · ';
  color: var(--color-text-muted);
}
.t-printer__fact--warning {
  color: var(--color-warning, var(--ik-tone-warning-fallback));
}
</style>
