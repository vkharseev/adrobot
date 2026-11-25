import { apiRequest } from './client'
import type {
  CampaignCreateRequest,
  CampaignDetails,
  CampaignEditor,
  CampaignSummary,
} from './types'

export function listCampaigns(): Promise<CampaignSummary[]> {
  return apiRequest<CampaignSummary[]>('/campaigns')
}

export function createCampaign(payload: CampaignCreateRequest): Promise<CampaignDetails> {
  return apiRequest<CampaignDetails>('/campaigns', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getCampaign(campaignId: string): Promise<CampaignDetails> {
  return apiRequest<CampaignDetails>(`/campaigns/${encodeURIComponent(campaignId)}`)
}

export function getCampaignEditor(campaignId: string): Promise<CampaignEditor> {
  return apiRequest<CampaignEditor>(
    `/campaigns/${encodeURIComponent(campaignId)}/streams`,
  )
}

export function publishCampaign(campaignId: string): Promise<CampaignDetails> {
  return apiRequest<CampaignDetails>(
    `/campaigns/${encodeURIComponent(campaignId)}/publish`,
    { method: 'POST' },
  )
}
