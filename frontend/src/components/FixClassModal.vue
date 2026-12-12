<script setup lang="ts">
import { CardRows, Icon, InlineNotice, Modal, Row, RowTile } from '@inator3000/ui-kit/v2'
import type { Thing } from '../api/contracts'

type ClassRef = NonNullable<Thing['slot']>['accepts_classes'][number]

// "not a SSD or HDD" pressed on a Thing in a slot that asks for either: which
// class it gets. One tap adds it; the page says how it went.
defineProps<{
  name: string
  classes: readonly ClassRef[]
  /** The class being added, while it is. */
  busy?: string
  failure?: string
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ pick: [cls: ClassRef] }>()
</script>

<template>
  <Modal v-model:show="show" :title="`Add a class to ${name}`" size="narrow" :busy="!!busy">
    <CardRows>
      <Row v-for="cls in classes" :key="cls.id" :disabled="!!busy" @activate="emit('pick', cls)">
        <template #leading>
          <RowTile><Icon name="part" /></RowTile>
        </template>
        <span class="t-line t-strong">{{ cls.name }}</span>
        <template #trailing>
          <span v-if="busy === cls.id" class="t-muted">Adding…</span>
        </template>
      </Row>
    </CardRows>
    <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
  </Modal>
</template>
