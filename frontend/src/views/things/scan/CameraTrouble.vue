<script setup lang="ts">
import { computed } from 'vue'
import { Button } from '@inator/ui-kit/v2'
import type { CameraProblem } from '@inator/ui-kit/codes'
import { BROWSERS, PROBLEM_TEXT, PROBLEM_TITLE, thisBrowser } from './cameraHelp'
import ScanArt from './ScanArt.vue'

// A camera problem in Scan's own words: a drawing instead of a black box,
// what happened, and for a blocked camera the steps in this browser (the
// other browsers' a disclosure away). Try again where trying can help.
const props = defineProps<{
  problem: CameraProblem
  retry?: () => void
  /** Drawing beside the words, not above them. */
  row?: boolean
}>()

const browser = thisBrowser()
const others = BROWSERS.filter((one) => one.id !== browser.id)
const canRetry = computed(
  () => props.retry && props.problem !== 'insecure' && props.problem !== 'unsupported',
)
</script>

<template>
  <div class="t-trouble" :class="{ 't-trouble--row': row }" role="status">
    <ScanArt :kind="problem === 'none' ? 'none' : 'blocked'" :size="row ? 88 : 112" />
    <div class="t-trouble__copy">
      <h2 class="t-trouble__title">{{ PROBLEM_TITLE[problem] }}</h2>
      <p class="t-trouble__text">{{ PROBLEM_TEXT[problem] }}</p>
      <template v-if="problem === 'denied'">
        <div class="t-trouble__browser">{{ browser.name }}</div>
        <ol class="t-trouble__steps">
          <li v-for="step in browser.steps" :key="step">{{ step }}</li>
        </ol>
        <details class="t-trouble__others">
          <summary>Another browser</summary>
          <div v-for="one in others" :key="one.id" class="t-trouble__other">
            <div class="t-trouble__browser">{{ one.name }}</div>
            <ol class="t-trouble__steps">
              <li v-for="step in one.steps" :key="step">{{ step }}</li>
            </ol>
          </div>
        </details>
      </template>
      <div v-if="canRetry" class="t-trouble__actions">
        <Button size="small" @click="retry?.()">Try again</Button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.t-trouble {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  max-width: 420px;
  margin: 0 auto;
  color: var(--color-text);
  text-align: center;
}
.t-trouble--row {
  flex-direction: row;
  align-items: flex-start;
  max-width: 560px;
  text-align: left;
}
.t-trouble__copy {
  display: grid;
  gap: 6px;
  min-width: 0;
}
.t-trouble__title {
  margin: 0;
  color: var(--color-text-strong);
  font-size: 17px;
  font-weight: 600;
}
.t-trouble__text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
.t-trouble__browser {
  margin-top: 6px;
  color: var(--color-text-dim);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.t-trouble__steps {
  margin: 0;
  padding-left: 20px;
  font-size: 14px;
  line-height: 1.5;
  text-align: left;
}
.t-trouble__others {
  color: var(--color-text-muted);
  font-size: 13px;
  text-align: left;
}
.t-trouble__others summary {
  cursor: pointer;
}
.t-trouble__other {
  margin-top: 4px;
}
.t-trouble__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: inherit;
  gap: 8px;
  margin-top: 8px;
}
.t-trouble:not(.t-trouble--row) .t-trouble__actions {
  justify-content: center;
}
</style>
