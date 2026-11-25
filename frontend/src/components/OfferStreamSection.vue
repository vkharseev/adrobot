<script setup lang="ts">
import { computed } from 'vue'

import type { CampaignEditor, Stream } from '../api/types'
import { formatFilterSummary } from '../utils/format'
import { syncStatusLabels, syncStatusTone } from '../utils/status'
import OfferAddForm from './OfferAddForm.vue'
import OfferRow from './OfferRow.vue'
import StatusBadge from './StatusBadge.vue'

const props = defineProps<{
  campaign: CampaignEditor
  stream: Stream
  busy: string | null
  published: boolean
}>()

const emit = defineEmits<{
  add: [payload: { offerId: number; name?: string }]
  remove: [offerLinkId: string]
  restore: [offerLinkId: string]
  pin: [offerLinkId: string]
  unpin: [offerLinkId: string]
  push: []
  cancel: []
}>()

const offers = computed(() =>
  [...(props.stream.offers ?? [])].sort(
    (left, right) => Number(left.is_archived) - Number(right.is_archived),
  ),
)

const pending = computed(() => props.stream.has_pending_changes)
const actionsDisabled = computed(() => props.busy !== null)
const pushDisabled = computed(
  () => actionsDisabled.value || !props.campaign.can_push,
)
const cancelDisabled = computed(
  () => actionsDisabled.value || !props.campaign.can_cancel,
)
</script>

<template>
  <section
    class="stream-section"
    :class="{ 'stream-section--pending': pending }"
    data-test="offer-stream-section"
  >
    <header class="stream-section__header">
      <div class="stream-section__title">
        <h2 class="stream-section__name">Offer Stream: {{ stream.name }}</h2>
        <StatusBadge
          :label="syncStatusLabels[stream.sync_status]"
          :tone="syncStatusTone(stream.sync_status)"
        />
        <span class="stream-section__meta">
          stream_id: {{ stream.keitaro_stream_id ?? 'не опубликован' }}
        </span>
        <span class="stream-section__meta">{{ formatFilterSummary(stream.filters) }}</span>
      </div>
      <div v-if="campaign.has_pending_changes" class="stream-section__actions">
        <button
          type="button"
          class="btn btn--primary btn--small"
          :disabled="pushDisabled"
          data-test="push-button"
          @click="emit('push')"
        >
          PUSH TO KT
        </button>
        <button
          type="button"
          class="btn btn--secondary btn--small"
          :disabled="cancelDisabled"
          data-test="cancel-button"
          @click="emit('cancel')"
        >
          CANCEL
        </button>
      </div>
    </header>

    <div class="stream-section__body">
      <p
        v-if="campaign.editor_status === 'unknown'"
        class="form-hint"
        data-test="editor-unknown-hint"
      >
        Результат синхронизации неизвестен; выполните Fetch Streams from KT.
      </p>
      <div v-if="offers.length === 0" class="empty-state">
        В потоке пока нет Offers.
      </div>
      <div v-else class="table-wrap">
        <table class="offer-table">
          <thead>
            <tr>
              <th>Offer</th>
              <th>Share</th>
              <th>Статус</th>
              <th>Действия</th>
            </tr>
          </thead>
          <tbody>
            <OfferRow
              v-for="offer in offers"
              :key="offer.id"
              :offer="offer"
              :disabled="actionsDisabled || !published"
              @remove="emit('remove', $event)"
              @restore="emit('restore', $event)"
              @pin="emit('pin', $event)"
              @unpin="emit('unpin', $event)"
            />
          </tbody>
        </table>
      </div>

      <OfferAddForm
        v-if="published"
        :campaign-id="campaign.id"
        :stream-id="stream.id"
        :disabled="actionsDisabled"
        @add="emit('add', $event)"
      />

      <p v-else class="form-hint">
        Добавление и изменение Offers доступны после публикации кампании.
      </p>
    </div>
  </section>
</template>
