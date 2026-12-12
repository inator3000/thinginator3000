<script setup lang="ts">
// A workspace with nothing in it yet, on Things and on the dashboard alike:
// what to do first, Add thing (owners and editors) and the import (owners).
import { Button, EmptyState } from '@inator3000/ui-kit/v2'

defineProps<{
  canAdd: boolean
  canImport: boolean
}>()
defineEmits<{
  add: []
  import: []
}>()
</script>

<template>
  <EmptyState
    title="No things yet"
    description="Add the first one: a room, a box, or anything you own."
  >
    <template v-if="canAdd || canImport" #actions>
      <Button v-if="canAdd" variant="primary" @click="$emit('add')">Add thing</Button>
      <Button v-if="canImport" variant="quiet" @click="$emit('import')">Import from a file</Button>
    </template>
  </EmptyState>
</template>
