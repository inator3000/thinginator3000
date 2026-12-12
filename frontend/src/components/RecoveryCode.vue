<script setup lang="ts">
import { ref } from 'vue'
import { Button } from '@inator3000/ui-kit/v2'
import { formatCode, recoveryLink } from '../lib/reservations'

// A visitor's recovery code for one public list: the key their browser keeps
// for it, to copy as it is or as the list's link with the code in its
// fragment (which never reaches a server). It works on this list only.
const props = defineProps<{ code: string; pageUrl: string }>()
const copied = ref<'code' | 'link' | 'failed' | null>(null)

async function copy(what: 'code' | 'link') {
  const text = what === 'code' ? formatCode(props.code) : recoveryLink(props.pageUrl, props.code)
  try {
    await navigator.clipboard.writeText(text)
    copied.value = what
  } catch {
    copied.value = 'failed'
  }
}
</script>

<template>
  <div class="p-code">
    <span class="p-code__label">Your code for this list</span>
    <span class="p-code__value t-mono" data-testid="recovery-code">{{ formatCode(code) }}</span>
    <span class="p-code__help">
      Keep it to see or undo your reservation on another device or browser. It works for this list
      only.
    </span>
    <span class="p-code__actions">
      <Button size="small" @click="copy('code')">Copy code</Button>
      <Button size="small" variant="quiet" @click="copy('link')">Copy link</Button>
    </span>
    <span v-if="copied" class="p-code__copied" role="status">
      {{
        copied === 'code'
          ? 'Code copied'
          : copied === 'link'
            ? 'Link copied: open it on the other device'
            : 'Copy it by hand: the browser did not allow it'
      }}
    </span>
  </div>
</template>

<style scoped>
.p-code {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  align-self: stretch;
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--color-surface-inset);
}
.p-code__label {
  color: var(--color-text-muted);
  font-size: 13px;
}
.p-code__value {
  color: var(--color-text-strong);
  font-size: 20px;
  font-weight: 700;
  letter-spacing: 0.06em;
  user-select: all;
}
.p-code__help {
  color: var(--color-text-muted);
  font-size: 13px;
  line-height: 1.45;
}
.p-code__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 2px;
}
.p-code__copied {
  color: var(--color-text-muted);
  font-size: 13px;
}
</style>
