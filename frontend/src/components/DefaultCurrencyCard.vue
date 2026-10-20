<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { FormField, FormSelect, SettingsSection } from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { currencyOptions } from '../lib/currency'
import { useSettingsStore } from '../stores/settings'

// Settings → Currency: what a price that names no currency is in. Nothing
// is converted; prices already recorded keep their own currency.
const settings = useSettingsStore()
const message = useMessage()
const saving = ref(false)
const failure = ref('')
const options = computed(() => currencyOptions(settings.defaultCurrency))
// Editors and viewers see the default; only owners get the picker.
const owner = ref(settings.canChange())

async function pick(value: string | number | null) {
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
  owner.value = settings.canChange()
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
    <FormField
      label="Default currency"
      :hint="
        owner
          ? 'Prices already recorded keep their own currency.'
          : 'The workspace’s owners change it.'
      "
      :error="failure"
      surface
    >
      <FormSelect
        :value="settings.defaultCurrency"
        :options="options"
        :loading="saving"
        :disabled="saving || !owner"
        filterable
        aria-label="Default currency"
        @update:value="pick"
      />
    </FormField>
  </SettingsSection>
</template>
