<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'

const props = defineProps<{
  open: boolean
  title: string
}>()

const emit = defineEmits<{
  close: []
}>()

function handleKeydown(event: KeyboardEvent): void {
  if (props.open && event.key === 'Escape') {
    emit('close')
  }
}

onMounted(() => window.addEventListener('keydown', handleKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', handleKeydown))
</script>

<template>
  <div
    v-if="open"
    class="modal-backdrop"
    data-test="modal-backdrop"
    @click.self="emit('close')"
  >
    <div class="modal" role="dialog" aria-modal="true" :aria-label="title">
      <div class="modal__header">
        <h2 class="modal__title">{{ title }}</h2>
        <button
          type="button"
          class="btn btn--ghost btn--icon"
          aria-label="Закрыть окно"
          @click="emit('close')"
        >
          ×
        </button>
      </div>
      <div class="modal__body">
        <slot />
      </div>
      <div class="modal__footer">
        <slot name="footer" />
      </div>
    </div>
  </div>
</template>
