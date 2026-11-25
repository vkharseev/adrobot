<script setup lang="ts">
import type { BadgeTone } from '../utils/status'

defineProps<{
  label: string
  tone: BadgeTone
}>()
</script>

<template>
  <span class="badge" :class="`badge--${tone}`">{{ label }}</span>
</template>
