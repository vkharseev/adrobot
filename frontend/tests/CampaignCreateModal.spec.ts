import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { createCampaign } from '../src/api/campaigns'
import { ApiError } from '../src/api/client'
import { getOffer, searchOffers } from '../src/api/offers'
import CampaignCreateModal from '../src/components/CampaignCreateModal.vue'
import { makeCampaign } from './fixtures'

vi.mock('../src/api/campaigns', () => ({
  createCampaign: vi.fn(),
  listCampaigns: vi.fn(),
  getCampaignEditor: vi.fn(),
  publishCampaign: vi.fn(),
  getCampaign: vi.fn(),
}))

vi.mock('../src/api/offers', () => ({
  searchOffers: vi.fn().mockResolvedValue([]),
  getOffer: vi.fn(),
}))

const offerFixture = { id: 101, name: 'Miaflow', country: ['RO'] }

const createCampaignMock = vi.mocked(createCampaign)
const searchOffersMock = vi.mocked(searchOffers)
const getOfferMock = vi.mocked(getOffer)

beforeEach(() => {
  searchOffersMock.mockResolvedValue([offerFixture])
  getOfferMock.mockResolvedValue(offerFixture)
})

async function selectGeo(
  wrapper: ReturnType<typeof mount>,
  query: string,
  code: string,
): Promise<void> {
  const input = wrapper.get('[data-test="campaign-geo"]')
  await input.trigger('focus')
  await input.setValue(query)
  const option = wrapper
    .findAll('[data-test="geo-option"]')
    .find((item) => item.text().startsWith(`${code} —`))
  if (!option) {
    throw new Error(`GEO-опция ${code} не найдена`)
  }
  await option.trigger('mousedown')
}

async function fillValidForm(wrapper: ReturnType<typeof mount>): Promise<void> {
  await wrapper.get('[data-test="campaign-name"]').setValue('New Campaign')
  await selectGeo(wrapper, 'AU', 'AU')
  await wrapper.get('[data-test="offer-search"]').setValue('101')
}

describe('CampaignCreateModal', () => {
  it('validates required fields', async () => {
    const wrapper = mount(CampaignCreateModal, { props: { open: true } })

    await wrapper.get('[data-test="create-campaign"]').trigger('click')

    expect(wrapper.text()).toContain('Укажите название кампании.')
    expect(wrapper.text()).toContain('Выберите GEO-код из справочника.')
    expect(wrapper.text()).toContain('Укажите положительный ID Offer.')
    expect(getOfferMock).not.toHaveBeenCalled()
    expect(createCampaignMock).not.toHaveBeenCalled()
  })

  it('filters GEO options by Russian name and selects a country', async () => {
    const wrapper = mount(CampaignCreateModal, { props: { open: true } })
    const input = wrapper.get('[data-test="campaign-geo"]')

    await input.trigger('focus')
    expect(wrapper.findAll('[data-test="geo-option"]').length).toBeGreaterThan(200)

    await input.setValue('Австрал')
    const options = wrapper.findAll('[data-test="geo-option"]')
    expect(options).toHaveLength(1)
    expect(options[0].text()).toBe('AU — Австралия')

    await options[0].trigger('mousedown')

    expect((input.element as HTMLInputElement).value).toBe('AU — Австралия')
    expect(wrapper.find('[data-test="geo-option"]').exists()).toBe(false)
  })

  it('creates a campaign with normalized GEO and validated Offer', async () => {
    createCampaignMock.mockResolvedValue(makeCampaign())
    const wrapper = mount(CampaignCreateModal, { props: { open: true } })

    await fillValidForm(wrapper)
    await wrapper.get('[data-test="create-campaign"]').trigger('click')
    await flushPromises()

    expect(getOfferMock).toHaveBeenCalledWith(101)
    expect(createCampaignMock).toHaveBeenCalledWith({
      name: 'New Campaign',
      geo_code: 'AU',
      keitaro_offer_id: 101,
      keitaro_offer_name: 'Miaflow',
      domain_id: 1813,
      group_id: 10332,
      traffic_source_id: 836,
    })
    expect(wrapper.emitted('created')).toHaveLength(1)
  })

  it('blocks creation when the Offer does not exist in Keitaro', async () => {
    getOfferMock.mockRejectedValue(new ApiError(404, 'Offer not found'))
    const wrapper = mount(CampaignCreateModal, { props: { open: true } })

    await wrapper.get('[data-test="campaign-name"]').setValue('New Campaign')
    await selectGeo(wrapper, 'AU', 'AU')
    await wrapper.get('[data-test="offer-search"]').setValue('100')
    await wrapper.get('[data-test="create-campaign"]').trigger('click')
    await flushPromises()

    expect(getOfferMock).toHaveBeenCalledWith(100)
    expect(createCampaignMock).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Offer 100 не найден в Keitaro.')
  })

  it('blocks creation when Keitaro is unavailable during Offer validation', async () => {
    getOfferMock.mockRejectedValue(
      new ApiError(503, 'Ошибка при обращении к Keitaro.'),
    )
    const wrapper = mount(CampaignCreateModal, { props: { open: true } })

    await wrapper.get('[data-test="campaign-name"]').setValue('New Campaign')
    await selectGeo(wrapper, 'AU', 'AU')
    await wrapper.get('[data-test="offer-search"]').setValue('101')
    await wrapper.get('[data-test="create-campaign"]').trigger('click')
    await flushPromises()

    expect(createCampaignMock).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Ошибка при обращении к Keitaro.')
  })

  it('prefills fixed stand catalog IDs and locks the fields', () => {
    const wrapper = mount(CampaignCreateModal, { props: { open: true } })

    const domain = wrapper.get('[data-test="campaign-domain"]')
      .element as HTMLInputElement
    const group = wrapper.get('[data-test="campaign-group"]')
      .element as HTMLInputElement
    const trafficSource = wrapper.get('[data-test="campaign-traffic-source"]')
      .element as HTMLInputElement

    expect(domain.value).toBe('1813')
    expect(group.value).toBe('10332')
    expect(trafficSource.value).toBe('836')
    expect(domain.disabled).toBe(true)
    expect(group.disabled).toBe(true)
    expect(trafficSource.disabled).toBe(true)
  })

  it('selects an Offer from the search results', async () => {
    vi.useFakeTimers()
    try {
      searchOffersMock.mockResolvedValue([
        {
          id: 101,
          name: 'Miaflow',
          country: ['RO'],
        },
      ])
      const wrapper = mount(CampaignCreateModal, { props: { open: true } })

      await wrapper.get('[data-test="offer-search"]').setValue('Mia')
      await vi.advanceTimersByTimeAsync(300)
      await flushPromises()

      expect(searchOffersMock).toHaveBeenCalledWith('Mia')
      await wrapper.get('.combobox-option').trigger('mousedown')

      const input = wrapper.get('[data-test="offer-search"]')
        .element as HTMLInputElement
      expect(input.value).toBe('[101] Miaflow')
    } finally {
      vi.useRealTimers()
    }
  })

  it('keeps form values on API error', async () => {
    createCampaignMock.mockRejectedValue(new ApiError(409, 'Кампания уже существует'))
    const wrapper = mount(CampaignCreateModal, { props: { open: true } })

    await fillValidForm(wrapper)
    await wrapper.get('[data-test="create-campaign"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Кампания уже существует')
    const input = wrapper.get('[data-test="campaign-name"]')
      .element as HTMLInputElement
    expect(input.value).toBe('New Campaign')
  })
})
