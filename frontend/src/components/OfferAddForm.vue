<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'

import { ApiError } from '../api/client'
import { listAvailableOffers } from '../api/streams'
import type { Offer } from '../api/types'
import { formatOfferLabel } from '../utils/format'

const props = defineProps<{
  campaignId: string
  streamId: string
  disabled: boolean
}>()

const emit = defineEmits<{
  add: [payload: { offerId: number; name?: string }]
}>()

const MIN_SEARCH_LENGTH = 2

const query = ref('')
const selectedId = ref<number | null>(null)
const selectedName = ref<string | null>(null)
const options = ref<Offer[]>([])
const loading = ref(false)
const error = ref('')
const open = ref(false)
let searchTimer: number | undefined
let requestSeq = 0

const canSearch = computed(
  () => query.value.trim().length >= MIN_SEARCH_LENGTH,
)

const showList = computed(
  () => open.value && canSearch.value && !props.disabled,
)

/** Отменить отложенный поиск и проигнорировать ответы устаревших запросов. */
function cancelPending(): void {
  if (searchTimer !== undefined) {
    window.clearTimeout(searchTimer)
    searchTimer = undefined
  }
  requestSeq += 1
}

function closeList(): void {
  open.value = false
}

onBeforeUnmount(() => {
  cancelPending()
})

async function load(search: string): Promise<void> {
  const requestId = ++requestSeq
  loading.value = true
  error.value = ''
  try {
    const result = await listAvailableOffers(
      props.campaignId,
      props.streamId,
      search,
    )
    if (requestId !== requestSeq) {
      return
    }
    options.value = result
  } catch (caught) {
    if (requestId !== requestSeq) {
      return
    }
    options.value = []
    error.value =
      caught instanceof ApiError ? caught.message : 'Не удалось загрузить Offers.'
  } finally {
    if (requestId === requestSeq) {
      loading.value = false
    }
  }
}

function onInput(): void {
  selectedId.value = null
  selectedName.value = null
  cancelPending()
  const search = query.value.trim()
  if (search.length < MIN_SEARCH_LENGTH) {
    options.value = []
    error.value = ''
    loading.value = false
    open.value = false
    return
  }
  open.value = true
  loading.value = true
  error.value = ''
  searchTimer = window.setTimeout(() => {
    searchTimer = undefined
    void load(search)
  }, 250)
}

function select(offer: Offer): void {
  selectedId.value = offer.id
  selectedName.value = offer.name
  query.value = formatOfferLabel(offer.id, offer.name)
  cancelPending()
  options.value = []
  error.value = ''
  loading.value = false
  open.value = false
}

function submit(): void {
  if (props.disabled || selectedId.value === null) {
    return
  }
  emit('add', {
    offerId: selectedId.value,
    name: selectedName.value ?? undefined,
  })
  query.value = ''
  selectedId.value = null
  selectedName.value = null
  cancelPending()
  options.value = []
  error.value = ''
  loading.value = false
  open.value = false
}
</script>

<template>
  <div class="add-offer">
    <div class="combobox">
      <input
        v-model="query"
        class="form-input"
        type="text"
        autocomplete="off"
        role="combobox"
        aria-autocomplete="list"
        :aria-expanded="showList"
        aria-label="Поиск Offer для добавления"
        :disabled="disabled"
        placeholder="Поиск Offer по номеру или имени"
        data-test="offer-add-search"
        @blur="closeList"
        @input="onInput"
      />
      <ul v-if="showList" class="combobox-list" role="listbox">
        <li v-if="loading" class="combobox-empty">Поиск...</li>
        <li v-else-if="error" class="combobox-empty">
          {{ error }} Выберите Offer из списка после восстановления поиска.
        </li>
        <li v-else-if="options.length === 0" class="combobox-empty">
          Ничего не найдено. Выберите Offer из списка.
        </li>
        <template v-else>
          <li
            v-for="offer in options"
            :key="offer.id"
            class="combobox-option"
            role="option"
            @mousedown.prevent="select(offer)"
          >
            {{ formatOfferLabel(offer.id, offer.name) }}
            <span v-if="offer.country?.length" class="offer-id">
              · {{ offer.country.join(', ') }}
            </span>
          </li>
        </template>
      </ul>
    </div>
    <button
      type="button"
      class="btn btn--primary"
      :disabled="disabled || selectedId === null"
      data-test="offer-add-submit"
      @click="submit"
    >
      ADD
    </button>
    <span v-if="error" class="form-hint">{{ error }}</span>
  </div>
</template>
