<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { demo, demoBannerText, demoNoticeText, isDemo, loadDemo } from '../../lib/demo'
import DemoCredits from './DemoCredits.vue'

// A public demo's line above the account (AppScaffold `#notice`): in the
// sidebar, and on a phone at the top of More. The data is reset on a
// schedule, and the next reset moves on while the page stays open; a
// collapsed sidebar keeps "Demo" with the whole sentence as its title.
defineProps<{ collapsed?: boolean }>()

const now = ref(new Date())
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  void loadDemo()
  timer = setInterval(() => {
    now.value = new Date()
  }, 30_000)
})
onBeforeUnmount(() => clearInterval(timer))
const line = computed(() => (demo.value ? demoNoticeText(demo.value, now.value) : ''))
const sentence = computed(() => (demo.value ? demoBannerText(demo.value, now.value) : ''))
</script>

<template>
  <div v-if="isDemo" class="demo-notice" data-testid="demo-notice" :title="sentence">
    <template v-if="collapsed"><span class="demo-notice__word">Demo</span></template>
    <template v-else>
      <span class="demo-notice__line">{{ line }}</span>
      <small class="demo-notice__credits"><DemoCredits /></small>
    </template>
  </div>
</template>

<style scoped>
.demo-notice {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.demo-notice__line {
  font-weight: 600;
}
.demo-notice__credits {
  font-size: 11px;
  line-height: 14px;
}
</style>
