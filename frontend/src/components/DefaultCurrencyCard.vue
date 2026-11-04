<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { SettingsSection } from '@inator/ui-kit'
import { ComboBox, Field } from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { currencyChoices } from '../lib/currency'
import { useSettingsStore } from '../stores/settings'

// Settings → Currency: what a price that names no currency is in. Nothing
// is converted; prices already recorded keep their own currency.
const settings = useSettingsStore()
const message = useMessage()
const saving = ref(false)
const failure = ref('')
const options = computed(() => currencyChoices(settings.defaultCurrency))
// Editors and viewers see the default; only owners get the picker.
const owner = ref(settings.isOwner())

async function pick(value: string | string[] | null) {
  if (!owner.value || typeof value !== 'string' || value === settings.defaultCurrency) return
  saving.value = true
  failure.value = ''
  try {
    await settings.saveDefaultCurrency(value)
    message.success(`New prices are in ${value} unless you pick another`)
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The default currency could not be saved')
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  owner.value = settings.isOwner()
  void settings.load()
})
</script>

<template>
  <SettingsSection
    title="Currency"
    subtitle="New things, imports and maintenance costs use it when no currency is given. Prices are never converted."
    padded
    :busy="saving"
  >
    <Field
      label="Default currency"
      :hint="
        owner
          ? 'Prices already recorded keep their own currency.'
          : 'The workspace’s owners change it.'
      "
      :error="failure"
    >
      <!-- Some 170 codes: a list to search through by code, symbol or name. -->
      <ComboBox
        :model-value="settings.defaultCurrency"
        :options="options"
        :loading="saving"
        :disabled="saving || !owner"
        aria-label="Default currency"
        @update:model-value="pick"
      />
    </Field>
  </SettingsSection>
</template>
