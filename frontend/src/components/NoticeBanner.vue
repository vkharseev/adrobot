<script setup lang="ts">
import type { NoticeKind } from '../utils/notice'

withDefaults(
  defineProps<{
    kind: NoticeKind
    title: string
    details?: string[]
    dismissible?: boolean
  }>(),
  {
    details: () => [],
    dismissible: true,
  },
)

const emit = defineEmits<{
  close: []
}>()
</script>

<template>
  <div class="notice" :class="`notice--${kind}`" role="status">
    <div>
      <p class="notice__title">{{ title }}</p>
      <ul v-if="details.length > 0" class="notice__details">
        <li v-for="detail in details" :key="detail">{{ detail }}</li>
      </ul>
      <slot />
    </div>
    <button
      v-if="dismissible"
      type="button"
      class="btn btn--ghost btn--small"
      aria-label="Закрыть уведомление"
      @click="emit('close')"
    >
      ×
    </button>
  </div>
</template>
