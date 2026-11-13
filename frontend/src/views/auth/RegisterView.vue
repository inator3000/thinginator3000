<script setup lang="ts">
import { SignUpPage } from '@inator/ui-kit/v2'
import { kit } from '../../api/client'
import ThingBackdrop from '../../components/auth/ThingBackdrop.vue'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()
</script>

<template>
  <SignUpPage
    logo-name="Thing"
    description="Start keeping track of your things."
    :register="
      (details) =>
        auth.register({
          username: details.username,
          password: details.password,
          // An invite, the first account's setup code, or none (open registration).
          invite_code: details.invite || undefined,
          email: details.email || undefined,
        })
    "
    :session-error="auth.sessionError"
    invite-hint="Paste the invite code from this instance admin."
    :registration="kit.registration"
  >
    <template #background><ThingBackdrop /></template>
  </SignUpPage>
</template>
