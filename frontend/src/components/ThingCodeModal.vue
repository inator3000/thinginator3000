<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Button, Icon, Modal, ModalFooter } from '@inator/ui-kit/v2'
import { QrCode, qrPng, qrSvg } from '@inator/ui-kit/codes'
import '@inator/ui-kit/codes.css'
import { downloadBlob } from '@inator/ui-kit/runtime'
import type { Thing } from '../api/contracts'
import { useCodeWorkspace } from '../lib/codeWorkspace'
import { SINGLE_FORMAT } from '../lib/labels'
import { thingCodeUrl } from '../lib/thingCodes'
import IncludeWorkspaceField from './IncludeWorkspaceField.vue'

// The Thing's QR code (⋮ → QR / label): its link, the code to download as
// PNG or SVG, and Print label, the label page for this one Thing. Include
// workspace decides whether the link names the open workspace.
const props = defineProps<{ thing: Thing }>()
const show = defineModel<boolean>('show', { required: true })
const router = useRouter()

const { include, codeWorkspace } = useCodeWorkspace()
const url = computed(() => thingCodeUrl(props.thing, codeWorkspace.value))
const fileName = computed(() => {
  const name = props.thing.asset_label || props.thing.name
  return `QR ${name}`.replace(/[\\/:*?"<>|]+/g, ' ').trim()
})

async function png() {
  downloadBlob(await qrPng(url.value, { scale: 12 }), `${fileName.value}.png`)
}
function svg() {
  downloadBlob(new Blob([qrSvg(url.value)], { type: 'image/svg+xml' }), `${fileName.value}.svg`)
}
function print() {
  show.value = false
  void router.push({ path: '/labels', query: { ids: props.thing.id, format: SINGLE_FORMAT } })
}
</script>

<template>
  <Modal v-model:show="show" title="QR code" :subtitle="thing.name" size="narrow">
    <div class="t-code">
      <div class="t-code__qr"><QrCode :value="url" :label="`QR code of ${thing.name}`" /></div>
      <div v-if="thing.asset_label" class="t-code__number">{{ thing.asset_label }}</div>
      <div class="t-code__url">{{ url }}</div>
      <p class="t-code__hint">The code holds only the link; it opens after sign-in.</p>
      <div class="t-code__workspace"><IncludeWorkspaceField v-model="include" /></div>
    </div>
    <template #footer>
      <ModalFooter>
        <Button @click="png">
          <template #icon><Icon name="download" /></template>
          PNG
        </Button>
        <Button @click="svg">
          <template #icon><Icon name="download" /></template>
          SVG
        </Button>
        <Button variant="primary" @click="print">Print label</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-code {
  display: grid;
  justify-items: center;
  gap: 10px;
}
.t-code__qr {
  width: min(240px, 70vw);
  border: 1px solid var(--color-border);
  border-radius: 10px;
  overflow: hidden;
}
.t-code__number {
  font-family: var(--inator-font-mono, ui-monospace, monospace);
  font-size: 18px;
  font-weight: 700;
}
.t-code__url {
  max-width: 100%;
  overflow: hidden;
  color: var(--color-text-muted);
  font-family: var(--inator-font-mono, ui-monospace, monospace);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
  user-select: all;
}
.t-code__workspace {
  justify-self: stretch;
  padding-top: 6px;
  border-top: 1px solid var(--color-border);
}
.t-code__hint {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
  text-align: center;
}
</style>
