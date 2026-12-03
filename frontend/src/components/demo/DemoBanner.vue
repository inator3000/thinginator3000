<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { InlineNotice } from '@inator/ui-kit/v2'
import { demo, demoBannerText, isDemo, loadDemo } from '../../lib/demo'
import DemoCredits from './DemoCredits.vue'

// On every page of a public demo, signed in or not: the data is reset on a
// schedule, and the time of the next reset moves on as the page stays open.
const now = ref(new Date())
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  void loadDemo()
  timer = setInterval(() => {
    now.value = new Date()
  }, 30_000)
})
onBeforeUnmount(() => clearInterval(timer))
const text = computed(() => (demo.value ? demoBannerText(demo.value, now.value) : ''))
</script>

<template>
  <InlineNotice v-if="isDemo" class="demo-banner" tone="info" data-testid="demo-banner">
    {{ text }} <DemoCredits />
  </InlineNotice>
</template>

<style scoped>
.demo-banner {
  margin: 8px 16px 0;
}
</style>
