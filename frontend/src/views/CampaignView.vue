<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { getCampaignEditor, publishCampaign } from '../api/campaigns'
import { ApiError } from '../api/client'
import {
  addOffer,
  cancelChanges,
  fetchStreams,
  pinOffer,
  pushStreams,
  removeOffer,
  restoreOffer,
  unpinOffer,
} from '../api/streams'
import type {
  CampaignEditor,
  EditorActionError,
  Stream,
  StreamOffer,
  StreamOfferAddRequest,
} from '../api/types'
import GeoStreamSection from '../components/GeoStreamSection.vue'
import ModalDialog from '../components/ModalDialog.vue'
import NoticeBanner from '../components/NoticeBanner.vue'
import OfferStreamSection from '../components/OfferStreamSection.vue'
import StatusBadge from '../components/StatusBadge.vue'
import { formatDate } from '../utils/format'
import type { Notice } from '../utils/notice'
import {
  editorStatusLabels,
  editorStatusTone,
  publishStatusLabels,
  publishStatusTone,
} from '../utils/status'

const props = defineProps<{
  campaignId: string
}>()

const campaign = ref<CampaignEditor | null>(null)
const loading = ref(true)
const loadError = ref('')
const busy = ref<string | null>(null)
const notice = ref<Notice | null>(null)
type ConfirmAction = 'fetch' | 'push' | 'cancel' | 'restore'
const confirmAction = ref<ConfirmAction | null>(null)
const pendingRestore = ref<StreamOffer | null>(null)

const confirmTitle = computed(() => {
  if (confirmAction.value === 'fetch') {
    return 'Получить данные из Keitaro?'
  }
  if (confirmAction.value === 'push') {
    return 'Отправить изменения в Keitaro?'
  }
  if (confirmAction.value === 'cancel') {
    return 'Отменить неопубликованные изменения?'
  }
  if (confirmAction.value === 'restore') {
    return 'Вернуть Offer в поток?'
  }
  return ''
})

const confirmMessage = computed(() => {
  if (confirmAction.value === 'fetch') {
    return 'Потоки и Offers кампании будут обновлены данными из Keitaro. Текущее состояние офферов может измениться.'
  }
  if (confirmAction.value === 'push') {
    return 'Локальные изменения Offers будут отправлены в Keitaro. Отменить их через CANCEL после отправки нельзя.'
  }
  if (confirmAction.value === 'cancel') {
    return 'Все локальные изменения Offers будут отменены, данные вернутся к последнему состоянию из Keitaro.'
  }
  if (confirmAction.value === 'restore') {
    const offer = pendingRestore.value
    const label = offer
      ? `[${offer.keitaro_offer_id}]${offer.name ? ` ${offer.name}` : ''}`
      : 'Offer'
    return `${label} будет возвращён в активный список потока. Веса будут перераспределены.`
  }
  return ''
})

const confirmSubmitLabel = computed(() => {
  if (confirmAction.value === 'fetch') {
    return 'Получить данные'
  }
  if (confirmAction.value === 'push') {
    return 'Отправить'
  }
  if (confirmAction.value === 'cancel') {
    return 'Отменить изменения'
  }
  if (confirmAction.value === 'restore') {
    return 'Вернуть'
  }
  return ''
})

const confirmDismissLabel = computed(() => {
  if (confirmAction.value === 'fetch') {
    return 'Отмена'
  }
  if (confirmAction.value === 'push') {
    return 'Отмена'
  }
  if (confirmAction.value === 'cancel') {
    return 'Не отменять'
  }
  if (confirmAction.value === 'restore') {
    return 'Не возвращать'
  }
  return 'Отмена'
})

function requestFetch(): void {
  if (busy.value === null) {
    confirmAction.value = 'fetch'
  }
}

function requestPush(): void {
  if (busy.value === null) {
    confirmAction.value = 'push'
  }
}

function requestCancel(): void {
  if (busy.value === null) {
    confirmAction.value = 'cancel'
  }
}

function requestRestore(offerLinkId: string): void {
  const stream = offerStream.value
  if (busy.value !== null || !stream) {
    return
  }
  const target = stream.offers?.find((offer) => offer.id === offerLinkId)
  if (!target) {
    return
  }
  pendingRestore.value = target
  confirmAction.value = 'restore'
}

function closeConfirmation(): void {
  confirmAction.value = null
  pendingRestore.value = null
}

async function runConfirmedAction(): Promise<void> {
  const action = confirmAction.value
  if (action === null) {
    return
  }
  confirmAction.value = null
  if (action === 'fetch') {
    await onFetch()
  } else if (action === 'push') {
    await onPush()
  } else if (action === 'cancel') {
    await onCancel()
  } else {
    const target = pendingRestore.value
    pendingRestore.value = null
    if (target) {
      await onRestore(target.id)
    }
  }
}

const offerStream = computed<Stream | undefined>(() =>
  campaign.value?.streams?.find((stream) => stream.kind === 'offer'),
)
const geoStream = computed<Stream | undefined>(() =>
  campaign.value?.streams?.find((stream) => stream.kind === 'geo'),
)
const published = computed(() => campaign.value?.can_fetch ?? false)
const fetchVisible = computed(() => {
  const current = campaign.value
  if (current === null || !current.can_fetch) {
    return false
  }
  return !current.has_pending_changes || current.editor_status === 'unknown'
})
const publishVisible = computed(
  () => campaign.value !== null && campaign.value.publish_status !== 'published',
)
const publishDisabled = computed(
  () =>
    busy.value !== null ||
    campaign.value === null ||
    campaign.value.publish_status === 'publishing',
)
const publishLabel = computed(() => {
  switch (campaign.value?.publish_status) {
    case 'publication_failed':
      return 'Повторить публикацию'
    case 'publication_unknown':
      return 'Проверить публикацию'
    case 'publishing':
      return 'Публикация...'
    default:
      return 'Publish'
  }
})

async function load(): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    campaign.value = await getCampaignEditor(props.campaignId)
  } catch (error) {
    loadError.value =
      error instanceof ApiError ? error.message : 'Не удалось загрузить кампанию.'
  } finally {
    loading.value = false
  }
}

async function refreshSilently(): Promise<void> {
  try {
    campaign.value = await getCampaignEditor(props.campaignId)
  } catch {
    // Текущее состояние сохраняется; ошибка уже показана пользователю.
  }
}

function setError(error: unknown): void {
  if (error instanceof ApiError) {
    const details = [...error.details]
    if (error.status === 0) {
      details.push('Проверьте, что Backend доступен.')
    }
    notice.value = { kind: 'error', title: error.message, details }
    return
  }
  notice.value = { kind: 'error', title: 'Не удалось выполнить операцию.' }
}

function formatEditorError(error: EditorActionError): string {
  const stream = error.stream_name ?? error.stream_id ?? 'поток'
  const offer = error.keitaro_offer_id
    ? `Offer ${error.keitaro_offer_id}`
    : error.offer_link_id ?? 'Offer'
  return `${stream} / ${offer}: ${error.message} (${error.code})`
}

async function runOperation(
  name: string,
  operation: () => Promise<CampaignEditor>,
  successTitle: string,
): Promise<void> {
  if (busy.value !== null) {
    return
  }
  busy.value = name
  notice.value = null
  try {
    campaign.value = await operation()
    notice.value = { kind: 'success', title: successTitle }
  } catch (error) {
    setError(error)
  } finally {
    busy.value = null
  }
}

async function onPublish(): Promise<void> {
  if (busy.value !== null || campaign.value === null) {
    return
  }
  busy.value = 'publish'
  notice.value = null
  try {
    const result = await publishCampaign(campaign.value.id)
    await refreshSilently()
    if (result.publish_status === 'published') {
      notice.value = { kind: 'success', title: 'Кампания опубликована в Keitaro.' }
    } else if (result.publish_status === 'publication_failed') {
      notice.value = {
        kind: 'error',
        title: 'Публикация завершилась ошибкой.',
      }
    } else {
      notice.value = {
        kind: 'warning',
        title: 'Результат публикации неизвестен. Повторите проверку.',
      }
    }
  } catch (error) {
    setError(error)
    await refreshSilently()
  } finally {
    busy.value = null
  }
}

async function onFetch(): Promise<void> {
  if (busy.value !== null) {
    return
  }
  busy.value = 'fetch'
  notice.value = null
  try {
    const next = await fetchStreams(props.campaignId)
    campaign.value = next
    if (next.warnings && next.warnings.length > 0) {
      notice.value = {
        kind: 'warning',
        title: 'Fetch выполнен с предупреждениями.',
        details: next.warnings,
      }
    } else {
      notice.value = { kind: 'success', title: 'Данные получены из Keitaro.' }
    }
  } catch (error) {
    setError(error)
  } finally {
    busy.value = null
  }
}

async function onPush(): Promise<void> {
  if (busy.value !== null) {
    return
  }
  busy.value = 'push'
  notice.value = null
  try {
    const response = await pushStreams(props.campaignId)
    campaign.value = response
    const details = (response.errors ?? []).map(formatEditorError)
    if (response.result === 'success') {
      notice.value = { kind: 'success', title: 'Изменения отправлены в Keitaro.' }
    } else if (response.result === 'no_changes') {
      notice.value = { kind: 'info', title: 'Нет изменений для отправки.' }
    } else if (response.result === 'partial') {
      notice.value = {
        kind: 'warning',
        title: 'Часть изменений отправлена; есть ошибки.',
        details,
      }
    } else {
      notice.value = {
        kind: 'error',
        title: 'Отправить изменения не удалось.',
        details,
      }
    }
  } catch (error) {
    setError(error)
  } finally {
    busy.value = null
  }
}

async function onCancel(): Promise<void> {
  await runOperation(
    'cancel',
    () => cancelChanges(props.campaignId),
    'Неопубликованные изменения отменены.',
  )
}

async function onAdd(payload: { offerId: number; name?: string }): Promise<void> {
  const stream = offerStream.value
  if (!stream) {
    return
  }
  const request: StreamOfferAddRequest = { keitaro_offer_id: payload.offerId }
  if (payload.name) {
    request.name = payload.name
  }
  await runOperation(
    'add',
    () => addOffer(props.campaignId, stream.id, request),
    'Offer добавлен локально.',
  )
}

async function onRemove(offerLinkId: string): Promise<void> {
  const stream = offerStream.value
  if (!stream) {
    return
  }
  await runOperation(
    'remove',
    () => removeOffer(props.campaignId, stream.id, offerLinkId),
    'Offer помечен как удалённый локально.',
  )
}

async function onRestore(offerLinkId: string): Promise<void> {
  const stream = offerStream.value
  if (!stream) {
    return
  }
  await runOperation(
    'restore',
    () => restoreOffer(props.campaignId, stream.id, offerLinkId),
    'Offer возвращён в список.',
  )
}

async function onPin(offerLinkId: string): Promise<void> {
  const stream = offerStream.value
  if (!stream) {
    return
  }
  await runOperation(
    'pin',
    () => pinOffer(props.campaignId, stream.id, offerLinkId),
    'Вес Offer зафиксирован.',
  )
}

async function onUnpin(offerLinkId: string): Promise<void> {
  const stream = offerStream.value
  if (!stream) {
    return
  }
  await runOperation(
    'unpin',
    () => unpinOffer(props.campaignId, stream.id, offerLinkId),
    'Фиксация веса снята.',
  )
}

onMounted(load)
watch(() => props.campaignId, load)
</script>

<template>
  <section>
    <div v-if="loading" class="card loading-state">Загрузка кампании...</div>

    <NoticeBanner
      v-else-if="loadError"
      kind="error"
      :title="loadError"
      data-test="campaign-load-error"
      @close="loadError = ''"
    >
      <button
        type="button"
        class="btn btn--secondary btn--small"
        data-test="retry-campaign-load"
        @click="load"
      >
        Повторить
      </button>
    </NoticeBanner>

    <template v-else-if="campaign">
      <div class="breadcrumb">
        <RouterLink to="/campaigns">Кампании</RouterLink>
        <span>/</span>
        <span>{{ campaign.name }}</span>
      </div>

      <header class="page-header">
        <div>
          <h1 class="page-title">{{ campaign.name }}</h1>
          <div class="campaign-meta">
            <span>Alias: <code>{{ campaign.alias }}</code></span>
            <span>
              Keitaro ID:
              <code>{{ campaign.keitaro_campaign_id ?? 'не опубликована' }}</code>
            </span>
            <span>Обновлена: {{ formatDate(campaign.updated_at) }}</span>
          </div>
          <div class="flags">
            <StatusBadge
              :label="publishStatusLabels[campaign.publish_status]"
              :tone="publishStatusTone(campaign.publish_status)"
            />
            <StatusBadge
              :label="editorStatusLabels[campaign.editor_status]"
              :tone="editorStatusTone(campaign.editor_status)"
            />
          </div>
        </div>
        <button
          v-if="publishVisible"
          type="button"
          class="btn btn--primary"
          :disabled="publishDisabled"
          data-test="publish-button"
          @click="onPublish"
        >
          {{ publishLabel }}
        </button>
      </header>

      <NoticeBanner
        v-if="notice"
        :kind="notice.kind"
        :title="notice.title"
        :details="notice.details"
        @close="notice = null"
      />

      <div v-if="fetchVisible" class="toolbar" style="margin-bottom: 14px">
        <button
          type="button"
          class="btn btn--secondary"
          :disabled="busy !== null"
          data-test="fetch-button"
          @click="requestFetch"
        >
          FETCH STREAMS FROM KT
        </button>
      </div>

      <OfferStreamSection
        v-if="offerStream"
        :campaign="campaign"
        :stream="offerStream"
        :busy="busy"
        :published="published"
        @add="onAdd"
        @remove="onRemove"
        @restore="requestRestore"
        @pin="onPin"
        @unpin="onUnpin"
        @push="requestPush"
        @cancel="requestCancel"
      />
      <div v-else class="card empty-state">Offer Stream не найден.</div>

      <GeoStreamSection v-if="geoStream" :stream="geoStream" />
      <div v-else class="card empty-state">Geo Stream не найден.</div>
    </template>
  </section>

  <ModalDialog
    :open="confirmAction !== null"
    :title="confirmTitle"
    @close="closeConfirmation"
  >
    <p class="confirm-text">{{ confirmMessage }}</p>
    <template #footer>
      <button
        type="button"
        class="btn btn--secondary"
        data-test="confirm-action-close"
        @click="closeConfirmation"
      >
        {{ confirmDismissLabel }}
      </button>
      <button
        type="button"
        class="btn"
        :class="confirmAction === 'cancel' ? 'btn--danger' : 'btn--primary'"
        data-test="confirm-action-submit"
        @click="runConfirmedAction"
      >
        {{ confirmSubmitLabel }}
      </button>
    </template>
  </ModalDialog>
</template>
