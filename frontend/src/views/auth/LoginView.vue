<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Button,
  InlineNotice,
  SignInPage,
  requestFailureMessage,
  safeNextPath,
} from '@inator/ui-kit/v2'
import ThingBackdrop from '../../components/auth/ThingBackdrop.vue'
import { hasCredentials, sso } from '../../api/client'
import { isApiError } from '@inator/ui-kit/api'
import { DEMO_RESETTING, demo, isDemo, loadDemo } from '../../lib/demo'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

// A public demo (THING_DEMO=1): one button signs in to the shared account,
// whose name and password are shown too; there is no account to make.
onMounted(() => void loadDemo())
const trying = ref(false)
const tryError = ref('')
async function tryDemo() {
  if (!demo.value?.username || !demo.value.password) return
  trying.value = true
  tryError.value = ''
  try {
    await auth.login(demo.value.username, demo.value.password)
    await router.push(safeNextPath(route.query.next, { fallback: '/' }))
  } catch (error) {
    // The published password refused: the reset is loading the seed.
    tryError.value =
      isApiError(error) && error.status === 401
        ? DEMO_RESETTING
        : requestFailureMessage(error, "Couldn't sign in to the demo")
  } finally {
    trying.value = false
  }
}
</script>

<template>
  <SignInPage
    logo-name="Thing"
    description="Your things are waiting."
    :login="(credentials) => auth.login(credentials.username, credentials.password)"
    :retry-session="auth.retrySession"
    :session-error="auth.sessionError"
    :has-credentials="hasCredentials"
    :register-path="isDemo ? undefined : '/register'"
    :sso="sso"
  >
    <template #background><ThingBackdrop /></template>
    <template v-if="isDemo" #footer>
      <div class="demo-sign-in" data-testid="demo-sign-in">
        <Button variant="primary" :loading="trying" @click="tryDemo">Try the demo</Button>
        <span>
          or sign in as <b>{{ demo?.username }}</b> with the password
          <b>{{ demo?.password }}</b>
        </span>
        <InlineNotice v-if="tryError" tone="error">{{ tryError }}</InlineNotice>
      </div>
    </template>
  </SignInPage>
</template>

<style scoped>
.demo-sign-in {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  text-align: center;
}
</style>
