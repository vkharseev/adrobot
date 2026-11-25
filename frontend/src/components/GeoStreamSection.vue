<script setup lang="ts">
import type { Stream } from '../api/types'
import {
  formatActionPayload,
  formatCountryFilter,
  formatFilterSummary,
} from '../utils/format'
import { syncStatusLabels, syncStatusTone } from '../utils/status'
import StatusBadge from './StatusBadge.vue'

defineProps<{
  stream: Stream
}>()
</script>

<template>
  <section class="stream-section" data-test="geo-stream-section">
    <header class="stream-section__header">
      <div class="stream-section__title">
        <h2 class="stream-section__name">Geo Stream: {{ stream.name }}</h2>
        <StatusBadge
          :label="syncStatusLabels[stream.sync_status]"
          :tone="syncStatusTone(stream.sync_status)"
        />
        <span class="stream-section__meta">
          stream_id: {{ stream.keitaro_stream_id ?? 'не опубликован' }}
        </span>
      </div>
    </header>
    <div class="stream-section__body">
      <div class="form-grid">
        <div class="form-field">
          <span class="form-label">GEO</span>
          <span>{{ stream.geo_code ?? '—' }}</span>
        </div>
        <div class="form-field">
          <span class="form-label">Фильтр страны</span>
          <span>{{ formatCountryFilter(stream.filters) }}</span>
        </div>
        <div class="form-field">
          <span class="form-label">Перенаправление</span>
          <span>{{ formatActionPayload(stream.action_payload) }}</span>
        </div>
        <div class="form-field">
          <span class="form-label">Фильтры</span>
          <span>{{ formatFilterSummary(stream.filters) }}</span>
        </div>
      </div>
    </div>
  </section>
</template>
