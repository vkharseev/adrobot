<script setup lang="ts">
import { computed } from 'vue'

import type { StreamOffer } from '../api/types'
import { formatWeight, formatWeightTitle } from '../utils/format'
import { syncStatusLabels, syncStatusTone } from '../utils/status'
import StatusBadge from './StatusBadge.vue'

const props = defineProps<{
  offer: StreamOffer
  disabled: boolean
}>()

const emit = defineEmits<{
  remove: [offerLinkId: string]
  restore: [offerLinkId: string]
  pin: [offerLinkId: string]
  unpin: [offerLinkId: string]
}>()

const pinLabel = computed(() =>
  props.offer.is_weight_locked ? 'Снять фиксацию веса' : 'Зафиксировать вес',
)

function togglePin(): void {
  if (props.disabled || props.offer.is_archived) {
    return
  }
  if (props.offer.is_weight_locked) {
    emit('unpin', props.offer.id)
  } else {
    emit('pin', props.offer.id)
  }
}
</script>

<template>
  <tr
    :class="{ 'offer-row--archived': offer.is_archived }"
    :data-test="`offer-row-${offer.keitaro_offer_id}`"
  >
    <td>
      <div class="offer-name">[{{ offer.keitaro_offer_id }}]</div>
      <div v-if="offer.name" class="offer-id">{{ offer.name }}</div>
    </td>
    <td>
      <span class="weight" :title="formatWeightTitle(offer.weight)">
        <span data-test="offer-weight">{{ formatWeight(offer.weight) }}</span>
        <button
          type="button"
          class="pin-button"
          data-test="offer-pin"
          :class="{ 'pin-button--active': offer.is_weight_locked }"
          :aria-label="pinLabel"
          :aria-pressed="offer.is_weight_locked"
          :title="pinLabel"
          :disabled="disabled || offer.is_archived"
          @click="togglePin"
        >
          <svg
            viewBox="0 0 24 24"
            width="15"
            height="15"
            aria-hidden="true"
            focusable="false"
          >
            <path
              fill="currentColor"
              d="M15 2l7 7-2 1-3 3 .5 4.5-2 2-4-4L5 22l-2-2 5.5-5.5-4-4 2-2 4.5.5 3-3 1-2z"
            />
          </svg>
        </button>
      </span>
    </td>
    <td>
      <StatusBadge
        :label="syncStatusLabels[offer.sync_status]"
        :tone="syncStatusTone(offer.sync_status)"
      />
    </td>
    <td>
      <button
        v-if="offer.is_archived"
        type="button"
        class="btn btn--secondary btn--small"
        :disabled="disabled"
        data-test="offer-restore"
        @click="emit('restore', offer.id)"
      >
        BRING BACK
      </button>
      <button
        v-else
        type="button"
        class="btn btn--secondary btn--small"
        :disabled="disabled"
        data-test="offer-remove"
        @click="emit('remove', offer.id)"
      >
        REMOVE
      </button>
    </td>
  </tr>
</template>
