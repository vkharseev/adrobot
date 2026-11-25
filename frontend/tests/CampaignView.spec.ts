import { flushPromises } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import { getCampaignEditor, publishCampaign } from '../src/api/campaigns'
import { ApiError } from '../src/api/client'
import {
  addOffer,
  cancelChanges,
  fetchStreams,
  listAvailableOffers,
  pinOffer,
  pushStreams,
  removeOffer,
  restoreOffer,
  unpinOffer,
} from '../src/api/streams'
import type { CampaignEditor, Stream, StreamOffer } from '../src/api/types'
import CampaignView from '../src/views/CampaignView.vue'
import {
  makeCampaign,
  makeGeoStream,
  makeOffer,
  makeOfferStream,
  makePushResponse,
} from './fixtures'
import { mountWithRouter } from './helpers'

vi.mock('../src/api/campaigns', () => ({
  getCampaignEditor: vi.fn(),
  publishCampaign: vi.fn(),
  listCampaigns: vi.fn(),
  createCampaign: vi.fn(),
  getCampaign: vi.fn(),
}))

vi.mock('../src/api/streams', () => ({
  addOffer: vi.fn(),
  cancelChanges: vi.fn(),
  fetchStreams: vi.fn(),
  pinOffer: vi.fn(),
  pushStreams: vi.fn(),
  removeOffer: vi.fn(),
  restoreOffer: vi.fn(),
  unpinOffer: vi.fn(),
  listAvailableOffers: vi.fn().mockResolvedValue([]),
}))

const getCampaignEditorMock = vi.mocked(getCampaignEditor)
const publishCampaignMock = vi.mocked(publishCampaign)
const addOfferMock = vi.mocked(addOffer)
const cancelChangesMock = vi.mocked(cancelChanges)
const fetchStreamsMock = vi.mocked(fetchStreams)
const listAvailableOffersMock = vi.mocked(listAvailableOffers)
const pinOfferMock = vi.mocked(pinOffer)
const pushStreamsMock = vi.mocked(pushStreams)
const removeOfferMock = vi.mocked(removeOffer)
const restoreOfferMock = vi.mocked(restoreOffer)
const unpinOfferMock = vi.mocked(unpinOffer)

function campaignWithOffers(
  offers: StreamOffer[],
  campaignOverrides: Partial<CampaignEditor> = {},
  streamOverrides: Partial<Stream> = {},
): CampaignEditor {
  return makeCampaign({
    streams: [makeOfferStream({ offers, ...streamOverrides }), makeGeoStream()],
    ...campaignOverrides,
  })
}

async function mountCampaign(campaign: CampaignEditor) {
  getCampaignEditorMock.mockResolvedValue(campaign)
  const result = await mountWithRouter(
    CampaignView,
    { props: { campaignId: campaign.id } },
    `/campaigns/${campaign.id}`,
  )
  await flushPromises()
  return result
}

describe('CampaignView', () => {
  it('renders Offer Stream above Geo Stream and keeps Geo read-only', async () => {
    const { wrapper } = await mountCampaign(makeCampaign())

    const names = wrapper
      .findAll('.stream-section__name')
      .map((heading) => heading.text())
    expect(names).toEqual(['Offer Stream: Offers', 'Geo Stream: Geo'])

    const geo = wrapper.get('[data-test="geo-stream-section"]')
    expect(geo.findAll('button')).toHaveLength(0)
    expect(geo.text()).toContain('AU')
    expect(geo.text()).toContain('https://google.com')
    expect(wrapper.find('[data-test="fetch-button"]').exists()).toBe(true)
  })

  it('enables ADD only after selecting an Offer and resets on edit', async () => {
    listAvailableOffersMock.mockResolvedValueOnce([
      { id: 102, name: 'Offer 102', country: ['RO'] },
    ])

    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      const { wrapper } = await mountCampaign(makeCampaign())
      const input = wrapper.get('[data-test="offer-add-search"]')
      const submit = wrapper.get('[data-test="offer-add-submit"]')

      expect(submit.attributes('disabled')).toBeDefined()

      await input.setValue('102')
      expect(submit.attributes('disabled')).toBeDefined()

      await vi.advanceTimersByTimeAsync(300)
      await flushPromises()
      expect(submit.attributes('disabled')).toBeDefined()

      await wrapper.get('.combobox-option').trigger('mousedown')
      expect(submit.attributes('disabled')).toBeUndefined()

      await input.setValue('1023')
      expect(submit.attributes('disabled')).toBeDefined()
    } finally {
      vi.useRealTimers()
    }
  })

  it('uses backend weights after ADD instead of recalculating them', async () => {
    const initial = campaignWithOffers([makeOffer(101, { weight: 100 })])
    const updated = campaignWithOffers(
      [
        makeOffer(101, { weight: 70, is_weight_locked: true }),
        makeOffer(102, { weight: 30 }),
      ],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )
    addOfferMock.mockResolvedValue(updated)
    listAvailableOffersMock.mockResolvedValueOnce([
      { id: 102, name: 'Offer 102', country: ['RO'] },
    ])

    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      const { wrapper } = await mountCampaign(initial)
      const input = wrapper.get('[data-test="offer-add-search"]')
      await input.setValue('102')
      await vi.advanceTimersByTimeAsync(300)
      await flushPromises()
      await wrapper.get('.combobox-option').trigger('mousedown')
      await wrapper.get('[data-test="offer-add-submit"]').trigger('click')
      await flushPromises()

      expect(addOfferMock).toHaveBeenCalledWith('campaign-1', 'offer-stream', {
        keitaro_offer_id: 102,
        name: 'Offer 102',
      })
      expect(wrapper.text()).toContain('70%')
      expect(wrapper.text()).toContain('30%')
      expect(wrapper.text()).not.toContain('50%')
    } finally {
      vi.useRealTimers()
    }
  })

  it('adds an offer selected from available search with its name', async () => {
    const initial = campaignWithOffers([makeOffer(101, { weight: 100 })])
    const updated = campaignWithOffers(
      [makeOffer(101, { weight: 50 }), makeOffer(102, { weight: 50 })],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )
    listAvailableOffersMock.mockResolvedValueOnce([
      { id: 102, name: 'Offer 102', country: ['RO'] },
    ])
    addOfferMock.mockResolvedValue(updated)

    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      const { wrapper } = await mountCampaign(initial)
      const input = wrapper.get('[data-test="offer-add-search"]')

      await input.trigger('focus')
      expect(wrapper.find('.combobox-list').exists()).toBe(false)
      expect(listAvailableOffersMock).not.toHaveBeenCalled()

      await input.setValue('102')
      await vi.advanceTimersByTimeAsync(300)
      await flushPromises()

      expect(listAvailableOffersMock).toHaveBeenCalledWith(
        'campaign-1',
        'offer-stream',
        '102',
      )
      await wrapper.get('.combobox-option').trigger('mousedown')
      await wrapper.get('[data-test="offer-add-submit"]').trigger('click')
      await flushPromises()

      expect(addOfferMock).toHaveBeenCalledWith('campaign-1', 'offer-stream', {
        keitaro_offer_id: 102,
        name: 'Offer 102',
      })
    } finally {
      vi.useRealTimers()
    }
  })

  it('shows the search list only from two characters while the input is active', async () => {
    const initial = campaignWithOffers([makeOffer(101, { weight: 100 })])

    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      const { wrapper } = await mountCampaign(initial)
      const input = wrapper.get('[data-test="offer-add-search"]')

      await input.trigger('focus')
      expect(wrapper.find('.combobox-list').exists()).toBe(false)

      await input.setValue('1')
      expect(wrapper.find('.combobox-list').exists()).toBe(false)

      await input.setValue('10')
      expect(wrapper.find('.combobox-list').exists()).toBe(true)

      await input.trigger('blur')
      expect(wrapper.find('.combobox-list').exists()).toBe(false)
    } finally {
      vi.useRealTimers()
    }
  })

  it('marks an offer as removed and offers BRING BACK', async () => {
    const initial = campaignWithOffers([makeOffer(101)])
    const updated = campaignWithOffers(
      [
        makeOffer(101, {
          weight: 0,
          is_archived: true,
          sync_status: 'pending_delete',
        }),
      ],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )
    removeOfferMock.mockResolvedValue(updated)

    const { wrapper } = await mountCampaign(initial)
    await wrapper.get('[data-test="offer-remove"]').trigger('click')
    await flushPromises()

    expect(removeOfferMock).toHaveBeenCalledWith(
      'campaign-1',
      'offer-stream',
      'offer-link-101',
    )
    expect(wrapper.get('[data-test="offer-weight"]').text()).toBe('0%')
    expect(wrapper.find('[data-test="offer-restore"]').exists()).toBe(true)
  })

  it('brings a removed offer back after confirmation', async () => {
    const initial = campaignWithOffers([
      makeOffer(101, { weight: 0, is_archived: true, sync_status: 'removed' }),
    ])
    const updated = campaignWithOffers([
      makeOffer(101, {
        weight: 100,
        is_weight_locked: true,
        sync_status: 'pending_create',
      }),
    ])
    restoreOfferMock.mockResolvedValue(updated)

    const { wrapper } = await mountCampaign(initial)
    await wrapper.get('[data-test="offer-restore"]').trigger('click')

    expect(wrapper.text()).toContain('Вернуть Offer в поток?')
    expect(restoreOfferMock).not.toHaveBeenCalled()

    await wrapper.get('[data-test="confirm-action-submit"]').trigger('click')
    await flushPromises()

    expect(restoreOfferMock).toHaveBeenCalledWith(
      'campaign-1',
      'offer-stream',
      'offer-link-101',
    )
    expect(wrapper.find('[data-test="offer-remove"]').exists()).toBe(true)
    expect(wrapper.get('[data-test="offer-pin"]').attributes('aria-pressed')).toBe(
      'true',
    )
  })

  it('does not restore an offer when confirmation is dismissed', async () => {
    const initial = campaignWithOffers([
      makeOffer(101, { weight: 0, is_archived: true, sync_status: 'removed' }),
    ])

    const { wrapper } = await mountCampaign(initial)
    await wrapper.get('[data-test="offer-restore"]').trigger('click')
    await wrapper.get('[data-test="confirm-action-close"]').trigger('click')

    expect(restoreOfferMock).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="confirm-action-submit"]').exists()).toBe(false)
  })

  it('pins and unpins an offer weight', async () => {
    const initial = campaignWithOffers([makeOffer(101, { weight: 50 })])
    pinOfferMock.mockResolvedValue(
      campaignWithOffers([
        makeOffer(101, { weight: 50, is_weight_locked: true }),
      ]),
    )
    unpinOfferMock.mockResolvedValue(
      campaignWithOffers([
        makeOffer(101, { weight: 50, is_weight_locked: false }),
      ]),
    )

    const { wrapper } = await mountCampaign(initial)
    await wrapper.get('[data-test="offer-pin"]').trigger('click')
    await flushPromises()

    expect(pinOfferMock).toHaveBeenCalledWith(
      'campaign-1',
      'offer-stream',
      'offer-link-101',
    )
    expect(wrapper.get('[data-test="offer-pin"]').attributes('aria-pressed')).toBe('true')

    await wrapper.get('[data-test="offer-pin"]').trigger('click')
    await flushPromises()

    expect(unpinOfferMock).toHaveBeenCalled()
    expect(wrapper.get('[data-test="offer-pin"]').attributes('aria-pressed')).toBe('false')
  })

  it('shows partial Push result and errors', async () => {
    const pending = campaignWithOffers(
      [makeOffer(101, { weight: 50, sync_status: 'pending_update' })],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )
    pushStreamsMock.mockResolvedValue(
      makePushResponse({
        streams: pending.streams,
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
        result: 'partial',
        errors: [
          {
            stream_name: 'Offers',
            keitaro_offer_id: 101,
            message: 'Ошибка обновления',
            code: 'remote_error',
          },
        ],
      }),
    )

    const { wrapper } = await mountCampaign(pending)
    await wrapper.get('[data-test="push-button"]').trigger('click')
    await wrapper.get('[data-test="confirm-action-submit"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Часть изменений отправлена; есть ошибки.')
    expect(wrapper.text()).toContain(
      'Offers / Offer 101: Ошибка обновления (remote_error)',
    )
  })

  it('retries initial campaign loading', async () => {
    getCampaignEditorMock.mockReset()
    getCampaignEditorMock.mockRejectedValueOnce(new ApiError(502, 'Ошибка загрузки'))
    getCampaignEditorMock.mockResolvedValueOnce(makeCampaign())

    const { wrapper } = await mountWithRouter(
      CampaignView,
      { props: { campaignId: 'campaign-1' } },
      '/campaigns/campaign-1',
    )
    await flushPromises()

    expect(wrapper.text()).toContain('Ошибка загрузки')
    await wrapper.get('[data-test="retry-campaign-load"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Test Campaign')
    expect(wrapper.find('[data-test="offer-stream-section"]').exists()).toBe(true)
  })

  it('keeps campaign data when Fetch fails', async () => {
    fetchStreamsMock.mockRejectedValue(new ApiError(502, 'Keitaro недоступен'))

    const { wrapper } = await mountCampaign(makeCampaign())
    await wrapper.get('[data-test="fetch-button"]').trigger('click')

    expect(wrapper.text()).toContain('Получить данные из Keitaro?')
    expect(fetchStreamsMock).not.toHaveBeenCalled()

    await wrapper.get('[data-test="confirm-action-submit"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Keitaro недоступен')
    expect(wrapper.text()).toContain('Test Campaign')
    expect(wrapper.find('[data-test="offer-stream-section"]').exists()).toBe(true)
  })

  it('does not Fetch when confirmation is dismissed', async () => {
    const { wrapper } = await mountCampaign(makeCampaign())
    await wrapper.get('[data-test="fetch-button"]').trigger('click')
    await wrapper.get('[data-test="confirm-action-close"]').trigger('click')

    expect(fetchStreamsMock).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="confirm-action-submit"]').exists()).toBe(false)
  })

  it('blocks Push and Cancel for unknown state and asks for Fetch', async () => {
    const unknown = campaignWithOffers(
      [makeOffer(101, { weight: 50, sync_status: 'unknown' })],
      {
        has_pending_changes: true,
        can_push: false,
        can_cancel: false,
        editor_status: 'unknown',
      },
      { has_pending_changes: true, editor_status: 'unknown' },
    )

    const { wrapper } = await mountCampaign(unknown)

    expect(wrapper.find('[data-test="editor-unknown-hint"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="fetch-button"]').exists()).toBe(true)
    expect(wrapper.get('[data-test="push-button"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-test="cancel-button"]').attributes('disabled')).toBeDefined()
  })

  it('hides Fetch when there are local pending changes', async () => {
    const pending = campaignWithOffers(
      [makeOffer(101, { weight: 50, sync_status: 'pending_update' })],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )

    const { wrapper } = await mountCampaign(pending)

    expect(wrapper.find('[data-test="fetch-button"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="push-button"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="cancel-button"]').exists()).toBe(true)
  })

  it('hides Fetch for failed pending changes', async () => {
    const failed = campaignWithOffers(
      [makeOffer(101, { weight: 50, sync_status: 'failed' })],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'failed',
      },
      { has_pending_changes: true, editor_status: 'failed' },
    )

    const { wrapper } = await mountCampaign(failed)

    expect(wrapper.find('[data-test="fetch-button"]').exists()).toBe(false)
  })

  it('cancels local changes after confirmation', async () => {
    const pending = campaignWithOffers(
      [makeOffer(101, { weight: 50, sync_status: 'pending_update' })],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )
    cancelChangesMock.mockResolvedValue(makeCampaign())

    const { wrapper } = await mountCampaign(pending)
    await wrapper.get('[data-test="cancel-button"]').trigger('click')

    expect(wrapper.text()).toContain('Отменить неопубликованные изменения?')
    expect(cancelChangesMock).not.toHaveBeenCalled()

    await wrapper.get('[data-test="confirm-action-submit"]').trigger('click')
    await flushPromises()

    expect(cancelChangesMock).toHaveBeenCalledWith('campaign-1')
    expect(wrapper.text()).toContain('Неопубликованные изменения отменены.')
  })

  it('does not Cancel when confirmation is dismissed', async () => {
    const pending = campaignWithOffers(
      [makeOffer(101, { weight: 50, sync_status: 'pending_update' })],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )

    const { wrapper } = await mountCampaign(pending)
    await wrapper.get('[data-test="cancel-button"]').trigger('click')
    await wrapper.get('[data-test="confirm-action-close"]').trigger('click')

    expect(cancelChangesMock).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="confirm-action-submit"]').exists()).toBe(false)
  })

  it('renders Publish for draft and hides it for published campaigns', async () => {
    const draft = makeCampaign({ publish_status: 'draft' })
    const first = await mountCampaign(draft)
    expect(first.wrapper.find('[data-test="publish-button"]').exists()).toBe(true)

    const published = makeCampaign({ publish_status: 'published' })
    const second = await mountCampaign(published)
    expect(second.wrapper.find('[data-test="publish-button"]').exists()).toBe(false)
  })

  it('shows retry label for failed publication', async () => {
    const failed = makeCampaign({ publish_status: 'publication_failed' })
    const { wrapper } = await mountCampaign(failed)

    expect(wrapper.get('[data-test="publish-button"]').text()).toBe(
      'Повторить публикацию',
    )
  })

  it('shows check label for unknown publication', async () => {
    const unknown = makeCampaign({ publish_status: 'publication_unknown' })
    const { wrapper } = await mountCampaign(unknown)

    expect(wrapper.get('[data-test="publish-button"]').text()).toBe(
      'Проверить публикацию',
    )
  })

  it('disables Publish while publishing is in progress', async () => {
    const publishing = makeCampaign({ publish_status: 'publishing' })
    const { wrapper } = await mountCampaign(publishing)

    expect(wrapper.get('[data-test="publish-button"]').attributes('disabled')).toBeDefined()
  })

  it('shows Fetch warnings', async () => {
    fetchStreamsMock.mockResolvedValue(
      makeCampaign({ warnings: ['Поток 999 имеет неподдерживаемый тип'] }),
    )

    const { wrapper } = await mountCampaign(makeCampaign())
    await wrapper.get('[data-test="fetch-button"]').trigger('click')
    await wrapper.get('[data-test="confirm-action-submit"]').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Fetch выполнен с предупреждениями.')
    expect(wrapper.text()).toContain('Поток 999 имеет неподдерживаемый тип')
  })

  it('shows successful Push result after confirmation', async () => {
    const pending = campaignWithOffers(
      [makeOffer(101, { weight: 50, sync_status: 'pending_update' })],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )
    pushStreamsMock.mockResolvedValue(
      makePushResponse({ streams: pending.streams, result: 'success', errors: [] }),
    )

    const { wrapper } = await mountCampaign(pending)
    await wrapper.get('[data-test="push-button"]').trigger('click')

    expect(wrapper.text()).toContain('Отправить изменения в Keitaro?')
    expect(pushStreamsMock).not.toHaveBeenCalled()

    await wrapper.get('[data-test="confirm-action-submit"]').trigger('click')
    await flushPromises()

    expect(pushStreamsMock).toHaveBeenCalledWith('campaign-1')
    expect(wrapper.text()).toContain('Изменения отправлены в Keitaro.')
  })

  it('does not Push when confirmation is dismissed', async () => {
    const pending = campaignWithOffers(
      [makeOffer(101, { weight: 50, sync_status: 'pending_update' })],
      {
        has_pending_changes: true,
        can_push: true,
        can_cancel: true,
        editor_status: 'pending',
      },
      { has_pending_changes: true, editor_status: 'pending' },
    )

    const { wrapper } = await mountCampaign(pending)
    await wrapper.get('[data-test="push-button"]').trigger('click')
    await wrapper.get('[data-test="confirm-action-close"]').trigger('click')

    expect(pushStreamsMock).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="confirm-action-submit"]').exists()).toBe(false)
  })

  it('publishes a draft and refreshes the campaign', async () => {
    const draft = makeCampaign({ publish_status: 'draft' })
    const published = makeCampaign({ publish_status: 'published' })
    publishCampaignMock.mockResolvedValue(published)

    const { wrapper } = await mountCampaign(draft)
    getCampaignEditorMock.mockResolvedValueOnce(published)
    await wrapper.get('[data-test="publish-button"]').trigger('click')
    await flushPromises()

    expect(publishCampaignMock).toHaveBeenCalledWith('campaign-1')
    expect(wrapper.text()).toContain('Кампания опубликована в Keitaro.')
  })

  it('disables actions while an operation is in progress', async () => {
    let resolveFetch: (campaign: CampaignEditor) => void = () => undefined
    const deferred = new Promise<CampaignEditor>((resolve) => {
      resolveFetch = resolve
    })
    fetchStreamsMock.mockReturnValue(deferred)

    const { wrapper } = await mountCampaign(makeCampaign())
    await wrapper.get('[data-test="fetch-button"]').trigger('click')
    await wrapper.get('[data-test="confirm-action-submit"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-test="fetch-button"]').attributes('disabled')).toBeDefined()

    resolveFetch(makeCampaign())
    await flushPromises()

    expect(wrapper.get('[data-test="fetch-button"]').attributes('disabled')).toBeUndefined()
  })
})
