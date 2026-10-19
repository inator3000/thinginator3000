<script setup lang="ts">
import { EmptyState, PageHeader, PageShell } from '@inator/ui-kit'
</script>

<template>
  <PageShell>
    <PageHeader title="Dashboard" />
    <EmptyState
      title="No things yet"
      description="Things you add, and where they are, will show up here."
    />
  </PageShell>
</template>
