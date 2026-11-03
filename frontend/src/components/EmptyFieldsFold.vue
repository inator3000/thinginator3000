<script setup lang="ts">
import { ref } from 'vue'
import { NIcon } from 'naive-ui'
import { AddOutline, RemoveOutline } from '@vicons/ionicons5'

// A card's empty fields, folded under one quiet row that opens them in place.
defineProps<{ count: number }>()
const open = ref(false)
</script>

<template>
  <div v-if="count" class="t-fold">
    <button
      type="button"
      class="t-empty-action t-fold__toggle"
      :aria-expanded="open"
      @click="open = !open"
    >
      <n-icon :size="15"><component :is="open ? RemoveOutline : AddOutline" /></n-icon>
      <span>{{
        open ? 'Hide empty fields' : `${count} empty ${count === 1 ? 'field' : 'fields'}`
      }}</span>
    </button>
    <div v-if="open" class="t-fold__body"><slot /></div>
  </div>
</template>
