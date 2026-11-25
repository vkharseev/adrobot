<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { listCampaigns } from '../api/campaigns'
import { ApiError } from '../api/client'
import type { CampaignDetails, CampaignSummary } from '../api/types'
import CampaignCreateModal from '../components/CampaignCreateModal.vue'
import NoticeBanner from '../components/NoticeBanner.vue'
import StatusBadge from '../components/StatusBadge.vue'
import { formatDate } from '../utils/format'
import { publishStatusLabels, publishStatusTone } from '../utils/status'

const router = useRouter()

const campaigns = ref<CampaignSummary[]>([])
const loading = ref(true)
const loadError = ref('')
const showCreate = ref(false)

async function load(): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    campaigns.value = await listCampaigns()
  } catch (error) {
    loadError.value =
      error instanceof ApiError ? error.message : 'Не удалось загрузить кампании.'
  } finally {
    loading.value = false
  }
}

function openCampaign(campaignId: string): void {
  void router.push({ name: 'campaign', params: { campaignId } })
}

function handleCreated(campaign: CampaignDetails): void {
  showCreate.value = false
  openCampaign(campaign.id)
}

onMounted(load)
</script>

<template>
  <section>
    <header class="page-header">
      <div>
        <h1 class="page-title">Кампании</h1>
        <p class="page-subtitle">Локальные кампании Adrobot и их состояние публикации.</p>
      </div>
      <button
        type="button"
        class="btn btn--primary"
        data-test="open-create-campaign"
        @click="showCreate = true"
      >
        Создать кампанию
      </button>
    </header>

    <NoticeBanner
      v-if="loadError"
      kind="error"
      :title="loadError"
      data-test="campaign-list-error"
      @close="loadError = ''"
    >
      <button
        type="button"
        class="btn btn--secondary btn--small"
        data-test="retry-campaign-list"
        @click="load"
      >
        Повторить
      </button>
    </NoticeBanner>

    <div v-if="loading" class="card loading-state">Загрузка кампаний...</div>

    <div v-else-if="campaigns.length === 0 && !loadError" class="card empty-state">
      Кампаний пока нет.
      <div class="toolbar" style="justify-content: center; margin-top: 12px">
        <button type="button" class="btn btn--primary" @click="showCreate = true">
          Создать кампанию
        </button>
      </div>
    </div>

    <div v-else-if="campaigns.length > 0" class="card table-wrap">
      <table class="table">
        <thead>
          <tr>
            <th>Название</th>
            <th>Alias</th>
            <th>Статус публикации</th>
            <th>Keitaro ID</th>
            <th>Обновлена</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="campaign in campaigns" :key="campaign.id">
            <td>{{ campaign.name }}</td>
            <td><code>{{ campaign.alias }}</code></td>
            <td>
              <StatusBadge
                :label="publishStatusLabels[campaign.publish_status]"
                :tone="publishStatusTone(campaign.publish_status)"
              />
            </td>
            <td>{{ campaign.keitaro_campaign_id ?? '—' }}</td>
            <td>{{ formatDate(campaign.updated_at) }}</td>
            <td>
              <button
                type="button"
                class="btn btn--secondary btn--small"
                data-test="edit-campaign"
                @click="openCampaign(campaign.id)"
              >
                Редактировать
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <CampaignCreateModal
      :open="showCreate"
      @close="showCreate = false"
      @created="handleCreated"
    />
  </section>
</template>
