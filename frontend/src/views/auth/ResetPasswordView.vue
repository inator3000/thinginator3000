<script setup lang="ts">
import { ResetPasswordPage } from '@inator3000/ui-kit/v2'
import { kit } from '../../api/client'
import ThingBackdrop from '../../components/auth/ThingBackdrop.vue'
</script>

<template>
  <!-- The link an admin's Reset password gives: /reset-password?code=… -->
  <ResetPasswordPage logo-name="Thing" :reset-password="kit.resetPassword">
    <template #background><ThingBackdrop /></template>
  </ResetPasswordPage>
</template>
