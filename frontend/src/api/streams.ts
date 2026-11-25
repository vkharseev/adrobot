import { apiRequest } from './client'
import type {
  CampaignEditor,
  EditorPushResponse,
  Offer,
  StreamOfferAddRequest,
} from './types'

function streamPath(campaignId: string, streamId: string): string {
  return `/campaigns/${encodeURIComponent(campaignId)}/streams/${encodeURIComponent(streamId)}`
}

export function fetchStreams(campaignId: string): Promise<CampaignEditor> {
  return apiRequest<CampaignEditor>(
    `/campaigns/${encodeURIComponent(campaignId)}/streams/fetch`,
    { method: 'POST' },
  )
}

export function pushStreams(campaignId: string): Promise<EditorPushResponse> {
  return apiRequest<EditorPushResponse>(
    `/campaigns/${encodeURIComponent(campaignId)}/streams/push`,
    { method: 'POST' },
  )
}

export function cancelChanges(campaignId: string): Promise<CampaignEditor> {
  return apiRequest<CampaignEditor>(
    `/campaigns/${encodeURIComponent(campaignId)}/streams/cancel`,
    { method: 'POST' },
  )
}

export function addOffer(
  campaignId: string,
  streamId: string,
  payload: StreamOfferAddRequest,
): Promise<CampaignEditor> {
  return apiRequest<CampaignEditor>(`${streamPath(campaignId, streamId)}/offers`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function removeOffer(
  campaignId: string,
  streamId: string,
  offerLinkId: string,
): Promise<CampaignEditor> {
  return apiRequest<CampaignEditor>(
    `${streamPath(campaignId, streamId)}/offers/${encodeURIComponent(offerLinkId)}`,
    { method: 'DELETE' },
  )
}

export function restoreOffer(
  campaignId: string,
  streamId: string,
  offerLinkId: string,
): Promise<CampaignEditor> {
  return apiRequest<CampaignEditor>(
    `${streamPath(campaignId, streamId)}/offers/${encodeURIComponent(offerLinkId)}/restore`,
    { method: 'POST' },
  )
}

export function pinOffer(
  campaignId: string,
  streamId: string,
  offerLinkId: string,
): Promise<CampaignEditor> {
  return apiRequest<CampaignEditor>(
    `${streamPath(campaignId, streamId)}/offers/${encodeURIComponent(offerLinkId)}/pin`,
    { method: 'POST' },
  )
}

export function unpinOffer(
  campaignId: string,
  streamId: string,
  offerLinkId: string,
): Promise<CampaignEditor> {
  return apiRequest<CampaignEditor>(
    `${streamPath(campaignId, streamId)}/offers/${encodeURIComponent(offerLinkId)}/pin`,
    { method: 'DELETE' },
  )
}

export function listAvailableOffers(
  campaignId: string,
  streamId: string,
  search?: string,
): Promise<Offer[]> {
  const query = search?.trim()
    ? `?search=${encodeURIComponent(search.trim())}`
    : ''
  return apiRequest<Offer[]>(
    `${streamPath(campaignId, streamId)}/offers/available${query}`,
  )
}
