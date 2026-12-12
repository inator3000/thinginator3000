<script setup lang="ts">
import { Checkbox } from '@inator3000/ui-kit/v2'
import type { ThingStatus } from '../api/contracts'
import { insideQuestion } from '../lib/statusInside'

// "Also mark the N things inside as gone": the question under a change of
// status on Things that hold others; absent while nothing inside would change.
defineProps<{ count: number; status: ThingStatus | null }>()
const on = defineModel<boolean>({ required: true })
</script>

<template>
  <Checkbox v-if="count > 0 && status" v-model="on">{{ insideQuestion(count, status) }}</Checkbox>
</template>
