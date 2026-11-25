<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'

import { createCampaign } from '../api/campaigns'
import { ApiError } from '../api/client'
import { getOffer, searchOffers } from '../api/offers'
import type { CampaignDetails, Offer } from '../api/types'
import {
  filterCountries,
  findCountryByCode,
  formatCountryLabel,
  type CountryOption,
} from '../utils/countries'
import { formatOfferLabel } from '../utils/format'
import ModalDialog from './ModalDialog.vue'
import NoticeBanner from './NoticeBanner.vue'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  close: []
  created: [campaign: CampaignDetails]
}>()

/**
 * Каталог тестового стенда доступен только для чтения,
 * поэтому ID домена, группы кампаний и источника трафика зафиксированы.
 */
const DEFAULT_DOMAIN_ID = '1813'
const DEFAULT_GROUP_ID = '10332'
const DEFAULT_TRAFFIC_SOURCE_ID = '836'

interface FormState {
  name: string
  geoQuery: string
  geoCode: string | null
  offerQuery: string
  offerId: number | null
  domainId: string
  groupId: string
  trafficSourceId: string
}

function emptyForm(): FormState {
  return {
    name: '',
    geoQuery: '',
    geoCode: null,
    offerQuery: '',
    offerId: null,
    domainId: DEFAULT_DOMAIN_ID,
    groupId: DEFAULT_GROUP_ID,
    trafficSourceId: DEFAULT_TRAFFIC_SOURCE_ID,
  }
}

const form = reactive<FormState>(emptyForm())
const errors = ref<Record<string, string>>({})
const submitting = ref(false)
const submitError = ref('')
const submitDetails = ref<string[]>([])

const offerOptions = ref<Offer[]>([])
const offersLoading = ref(false)
const offersError = ref('')
const showOfferList = ref(false)
const showGeoList = ref(false)
let searchTimer: number | undefined

const geoNeedle = computed(() => {
  const query = form.geoQuery.trim()
  if (form.geoCode) {
    const selected = findCountryByCode(form.geoCode)
    if (selected && query === formatCountryLabel(selected)) {
      return ''
    }
  }
  return query
})

const visibleCountries = computed(() => filterCountries(geoNeedle.value))

const manualOfferId = computed<number | null>(() => {
  const value = form.offerQuery.trim()
  if (!/^\d+$/.test(value)) {
    return null
  }
  const parsed = Number(value)
  return parsed > 0 ? parsed : null
})

const effectiveOfferId = computed<number | null>(
  () => form.offerId ?? manualOfferId.value,
)

function clearErrors(): void {
  errors.value = {}
  submitError.value = ''
  submitDetails.value = []
}

function cancelOfferSearch(): void {
  if (searchTimer !== undefined) {
    window.clearTimeout(searchTimer)
    searchTimer = undefined
  }
}

function resetForm(): void {
  cancelOfferSearch()
  Object.assign(form, emptyForm())
  offerOptions.value = []
  offersError.value = ''
  showOfferList.value = false
  showGeoList.value = false
  clearErrors()
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      clearErrors()
    }
  },
)

onBeforeUnmount(() => {
  cancelOfferSearch()
})

async function loadOffers(query: string): Promise<void> {
  offersLoading.value = true
  offersError.value = ''
  try {
    offerOptions.value = await searchOffers(query)
  } catch (error) {
    offerOptions.value = []
    offersError.value =
      error instanceof ApiError ? error.message : 'Не удалось загрузить Offers.'
  } finally {
    offersLoading.value = false
  }
}

function scheduleOfferSearch(): void {
  form.offerId = null
  showOfferList.value = true
  if (searchTimer !== undefined) {
    window.clearTimeout(searchTimer)
  }
  searchTimer = window.setTimeout(() => {
    void loadOffers(form.offerQuery)
  }, 250)
}

function openOfferList(): void {
  showOfferList.value = true
  if (offerOptions.value.length === 0 && !offersLoading.value) {
    void loadOffers(form.offerQuery)
  }
}

function selectOffer(offer: Offer): void {
  cancelOfferSearch()
  form.offerId = offer.id
  form.offerQuery = formatOfferLabel(offer.id, offer.name)
  showOfferList.value = false
}

function openGeoList(): void {
  showGeoList.value = true
}

function scheduleGeoSearch(): void {
  form.geoCode = null
  showGeoList.value = true
}

function selectCountry(country: CountryOption): void {
  form.geoCode = country.code
  form.geoQuery = formatCountryLabel(country)
  showGeoList.value = false
}

function isPositiveInteger(value: string | number): boolean {
  const text = String(value).trim()
  return /^\d+$/.test(text) && Number(text) > 0
}

function validate(): boolean {
  const next: Record<string, string> = {}
  if (!form.name.trim()) {
    next.name = 'Укажите название кампании.'
  } else if (form.name.trim().length > 255) {
    next.name = 'Название не должно превышать 255 символов.'
  }
  if (form.geoCode === null) {
    next.geoCode = 'Выберите GEO-код из справочника.'
  }
  if (effectiveOfferId.value === null) {
    next.offerId = 'Укажите положительный ID Offer.'
  }
  if (!isPositiveInteger(form.domainId)) {
    next.domainId = 'Укажите положительный ID домена.'
  }
  if (!isPositiveInteger(form.groupId)) {
    next.groupId = 'Укажите положительный ID группы.'
  }
  if (!isPositiveInteger(form.trafficSourceId)) {
    next.trafficSourceId = 'Укажите положительный ID источника трафика.'
  }
  errors.value = next
  return Object.keys(next).length === 0
}

async function submit(): Promise<void> {
  if (submitting.value) {
    return
  }
  clearErrors()
  const geoCode = form.geoCode
  const offerId = effectiveOfferId.value
  if (!validate() || geoCode === null || offerId === null) {
    return
  }
  cancelOfferSearch()

  submitting.value = true
  try {
    let offer: Offer
    try {
      offer = await getOffer(offerId)
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        submitError.value = `Offer ${offerId} не найден в Keitaro.`
        submitDetails.value = []
        return
      }
      throw error
    }

    const campaign = await createCampaign({
      name: form.name.trim(),
      geo_code: geoCode,
      keitaro_offer_id: offer.id,
      keitaro_offer_name: offer.name,
      domain_id: Number(form.domainId),
      group_id: Number(form.groupId),
      traffic_source_id: Number(form.trafficSourceId),
    })
    resetForm()
    emit('created', campaign)
  } catch (error) {
    if (error instanceof ApiError) {
      submitError.value = error.message
      submitDetails.value = error.details
    } else {
      submitError.value = 'Не удалось создать кампанию.'
    }
  } finally {
    submitting.value = false
  }
}

function close(): void {
  if (!submitting.value) {
    emit('close')
  }
}
</script>

<template>
  <ModalDialog :open="open" title="Новая кампания" @close="close">
    <NoticeBanner
      v-if="submitError"
      kind="error"
      :title="submitError"
      :details="submitDetails"
      @close="submitError = ''"
    />

    <form class="form-grid" @submit.prevent="submit">
      <label class="form-field form-field--full">
        <span class="form-label">Название кампании</span>
        <input
          v-model="form.name"
          class="form-input"
          type="text"
          maxlength="255"
          autocomplete="off"
          data-test="campaign-name"
        />
        <span v-if="errors.name" class="form-error">{{ errors.name }}</span>
      </label>

      <div class="form-field">
        <span class="form-label">GEO-код</span>
        <div class="combobox">
          <input
            v-model="form.geoQuery"
            class="form-input"
            type="text"
            autocomplete="off"
            role="combobox"
            aria-autocomplete="list"
            aria-label="GEO-код"
            :aria-expanded="showGeoList"
            placeholder="Начните вводить код или страну"
            data-test="campaign-geo"
            @focus="openGeoList"
            @input="scheduleGeoSearch"
          />
          <ul v-if="showGeoList" class="combobox-list" role="listbox">
            <li v-if="visibleCountries.length === 0" class="combobox-empty">
              Страна не найдена.
            </li>
            <template v-else>
              <li
                v-for="country in visibleCountries"
                :key="country.code"
                class="combobox-option"
                role="option"
                data-test="geo-option"
                @mousedown.prevent="selectCountry(country)"
              >
                {{ formatCountryLabel(country) }}
              </li>
            </template>
          </ul>
        </div>
        <span v-if="errors.geoCode" class="form-error">{{ errors.geoCode }}</span>
      </div>

      <div class="form-field">
        <span class="form-label">Offer Keitaro</span>
        <div class="combobox">
          <input
            v-model="form.offerQuery"
            class="form-input"
            type="text"
            autocomplete="off"
            role="combobox"
            aria-autocomplete="list"
            aria-label="Offer Keitaro"
            :aria-expanded="showOfferList"
            placeholder="Поиск по номеру или имени"
            data-test="offer-search"
            @focus="openOfferList"
            @input="scheduleOfferSearch"
          />
          <ul v-if="showOfferList" class="combobox-list" role="listbox">
            <li v-if="offersLoading" class="combobox-empty">Поиск...</li>
            <li v-else-if="offersError" class="combobox-empty">
              {{ offersError }} Можно ввести ID вручную; он будет проверен при
              создании.
            </li>
            <li v-else-if="offerOptions.length === 0" class="combobox-empty">
              Ничего не найдено. Можно ввести ID вручную; он будет проверен при
              создании.
            </li>
            <template v-else>
              <li
                v-for="offer in offerOptions"
                :key="offer.id"
                class="combobox-option"
                role="option"
                @mousedown.prevent="selectOffer(offer)"
              >
                {{ formatOfferLabel(offer.id, offer.name) }}
                <span v-if="offer.country?.length" class="offer-id">
                  · {{ offer.country.join(', ') }}
                </span>
              </li>
            </template>
          </ul>
        </div>
        <span v-if="errors.offerId" class="form-error">{{ errors.offerId }}</span>
        <span v-if="offersError" class="form-hint">
          Поиск недоступен; можно указать ID Offer вручную — он будет проверен
          при создании.
        </span>
      </div>

      <div class="form-hint form-field--full">
        Домен, группа кампаний и источник трафика зафиксированы каталогом стенда.
      </div>

      <label class="form-field">
        <span class="form-label">ID домена</span>
        <input
          v-model="form.domainId"
          class="form-input"
          type="number"
          min="1"
          inputmode="numeric"
          disabled
          data-test="campaign-domain"
        />
        <span v-if="errors.domainId" class="form-error">{{ errors.domainId }}</span>
      </label>

      <label class="form-field">
        <span class="form-label">ID группы</span>
        <input
          v-model="form.groupId"
          class="form-input"
          type="number"
          min="1"
          inputmode="numeric"
          disabled
          data-test="campaign-group"
        />
        <span v-if="errors.groupId" class="form-error">{{ errors.groupId }}</span>
      </label>

      <label class="form-field">
        <span class="form-label">ID источника трафика</span>
        <input
          v-model="form.trafficSourceId"
          class="form-input"
          type="number"
          min="1"
          inputmode="numeric"
          disabled
          data-test="campaign-traffic-source"
        />
        <span v-if="errors.trafficSourceId" class="form-error">
          {{ errors.trafficSourceId }}
        </span>
      </label>
    </form>

    <template #footer>
      <button type="button" class="btn btn--secondary" :disabled="submitting" @click="close">
        Отмена
      </button>
      <button
        type="button"
        class="btn btn--primary"
        :disabled="submitting"
        data-test="create-campaign"
        @click="submit"
      >
        {{ submitting ? 'Создание...' : 'Создать' }}
      </button>
    </template>
  </ModalDialog>
</template>
