<script setup lang="ts">
// The Thing form's fields in two columns; one on a narrow phone.
</script>

<template>
  <div class="t-form__grid"><slot /></div>
</template>

<style scoped>
.t-form__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.t-form__grid :deep(.n-date-picker),
.t-form__grid :deep(.n-input-number) {
  width: 100%;
}
@media (max-width: 480px) {
  .t-form__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
