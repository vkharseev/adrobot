import { flushPromises } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../src/api/client'
import { listCampaigns } from '../src/api/campaigns'
import CampaignCreateModal from '../src/components/CampaignCreateModal.vue'
import CampaignListView from '../src/views/CampaignListView.vue'
import { makeCampaign, makeCampaignSummary } from './fixtures'
import { mountWithRouter } from './helpers'

vi.mock('../src/api/campaigns', () => ({
  listCampaigns: vi.fn(),
  createCampaign: vi.fn(),
  getCampaignEditor: vi.fn(),
  publishCampaign: vi.fn(),
  getCampaign: vi.fn(),
}))

vi.mock('../src/api/offers', () => ({
  searchOffers: vi.fn().mockResolvedValue([]),
}))

const listCampaignsMock = vi.mocked(listCampaigns)

beforeEach(() => {
  listCampaignsMock.mockResolvedValue([makeCampaignSummary()])
})

describe('CampaignListView', () => {
  it('renders local campaigns', async () => {
    const { wrapper } = await mountWithRouter(CampaignListView)
    await flushPromises()

    expect(listCampaignsMock).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('Test Campaign')
    expect(wrapper.text()).toContain('adrobot-test')
    expect(wrapper.text()).toContain('Опубликована')
  })

  it('opens the campaign editor from the edit button', async () => {
    const { wrapper, router } = await mountWithRouter(CampaignListView)
    await flushPromises()

    await wrapper.get('[data-test="edit-campaign"]').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('campaign')
    expect(router.currentRoute.value.params.campaignId).toBe('campaign-1')
  })

  it('opens the create campaign modal', async () => {
    const { wrapper } = await mountWithRouter(CampaignListView)
    await flushPromises()

    await wrapper.get('[data-test="open-create-campaign"]').trigger('click')

    expect(wrapper.text()).toContain('Новая кампания')
  })

  it('navigates to the created campaign', async () => {
    const { wrapper, router } = await mountWithRouter(CampaignListView)
    await flushPromises()

    wrapper.findComponent(CampaignCreateModal).vm.$emit('created', makeCampaign())
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('campaign')
    expect(router.currentRoute.value.params.campaignId).toBe('campaign-1')
  })

  it('renders empty state', async () => {
    listCampaignsMock.mockResolvedValueOnce([])
    const { wrapper } = await mountWithRouter(CampaignListView)
    await flushPromises()

    expect(wrapper.text()).toContain('Кампаний пока нет')
  })

  it('renders a list error and retries loading', async () => {
    listCampaignsMock.mockRejectedValueOnce(new ApiError(502, 'Ошибка Keitaro'))
    listCampaignsMock.mockResolvedValueOnce([makeCampaignSummary()])
    const { wrapper } = await mountWithRouter(CampaignListView)
    await flushPromises()

    expect(wrapper.text()).toContain('Ошибка Keitaro')
    expect(wrapper.find('[data-test="campaign-list-error"]').exists()).toBe(true)

    await wrapper.get('[data-test="retry-campaign-list"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Test Campaign')
    expect(wrapper.find('[data-test="campaign-list-error"]').exists()).toBe(false)
  })
})
