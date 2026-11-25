import type {
  CampaignEditor,
  CampaignSummary,
  EditorPushResponse,
  Stream,
  StreamOffer,
} from '../src/api/types'

export function makeStreamOffer(overrides: Partial<StreamOffer> = {}): StreamOffer {
  return {
    id: 'offer-link-101',
    keitaro_offer_id: 101,
    keitaro_offer_stream_id: 501,
    name: 'Miaflow [BEAUTY-RO-BE_0009]',
    weight: 100,
    is_weight_locked: false,
    is_archived: false,
    sync_status: 'synced',
    ...overrides,
  }
}

export function makeOffer(
  offerId: number,
  overrides: Partial<StreamOffer> = {},
): StreamOffer {
  return makeStreamOffer({
    id: `offer-link-${offerId}`,
    keitaro_offer_id: offerId,
    keitaro_offer_stream_id: 500 + offerId,
    name: `Offer ${offerId}`,
    ...overrides,
  })
}

export function makeGeoStream(overrides: Partial<Stream> = {}): Stream {
  return {
    id: 'geo-stream',
    campaign_id: 'campaign-1',
    keitaro_stream_id: 5001,
    name: 'Geo',
    kind: 'geo',
    keitaro_type: 'regular',
    schema: 'redirect',
    action_type: 'http',
    action_payload: 'https://google.com',
    geo_code: 'AU',
    filters: [{ name: 'country', mode: 'accept', payload: ['AU'] }],
    sync_status: 'synced',
    offers: [],
    has_pending_changes: false,
    editor_status: 'synced',
    ...overrides,
  }
}

export function makeOfferStream(overrides: Partial<Stream> = {}): Stream {
  return {
    id: 'offer-stream',
    campaign_id: 'campaign-1',
    keitaro_stream_id: 5002,
    name: 'Offers',
    kind: 'offer',
    keitaro_type: 'regular',
    schema: 'landings',
    action_type: 'http',
    action_payload: null,
    geo_code: null,
    filters: [],
    sync_status: 'synced',
    offers: [makeStreamOffer()],
    has_pending_changes: false,
    editor_status: 'synced',
    ...overrides,
  }
}

export function makeCampaign(overrides: Partial<CampaignEditor> = {}): CampaignEditor {
  return {
    id: 'campaign-1',
    keitaro_campaign_id: 777,
    name: 'Test Campaign',
    alias: 'adrobot-test',
    domain_id: 1,
    group_id: 2,
    traffic_source_id: 3,
    state: 'active',
    publish_status: 'published',
    published_at: '2026-11-22T10:00:00Z',
    created_at: '2026-11-22T10:00:00Z',
    updated_at: '2026-11-22T10:00:00Z',
    streams: [makeOfferStream(), makeGeoStream()],
    warnings: [],
    has_pending_changes: false,
    editor_status: 'synced',
    can_fetch: true,
    can_push: false,
    can_cancel: false,
    ...overrides,
  }
}

export function makeCampaignSummary(
  overrides: Partial<CampaignSummary> = {},
): CampaignSummary {
  const campaign = makeCampaign()
  return {
    id: campaign.id,
    keitaro_campaign_id: campaign.keitaro_campaign_id,
    name: campaign.name,
    alias: campaign.alias,
    domain_id: campaign.domain_id,
    group_id: campaign.group_id,
    traffic_source_id: campaign.traffic_source_id,
    state: campaign.state,
    publish_status: campaign.publish_status,
    published_at: campaign.published_at,
    created_at: campaign.created_at,
    updated_at: campaign.updated_at,
    ...overrides,
  }
}

export function makePushResponse(
  overrides: Partial<EditorPushResponse> = {},
): EditorPushResponse {
  return {
    ...makeCampaign(),
    result: 'success',
    errors: [],
    ...overrides,
  }
}
