import type { components } from './generated/schema'

export type CampaignSummary = components['schemas']['CampaignResponse']
export type CampaignDetails = components['schemas']['CampaignDetailsResponse']
export type CampaignEditor = components['schemas']['CampaignEditorResponse']
export type CampaignCreateRequest = components['schemas']['CampaignCreateRequest']
export type EditorActionError = components['schemas']['EditorActionError']
export type EditorPushResponse = components['schemas']['EditorPushResponse']
export type Offer = components['schemas']['OfferResponse']
export type PublishStatus = components['schemas']['PublishStatus']
export type Stream = components['schemas']['StreamResponse']
export type StreamKind = components['schemas']['StreamKind']
export type StreamOffer = components['schemas']['StreamOfferResponse']
export type StreamOfferAddRequest = components['schemas']['StreamOfferAddRequest']
export type SyncStatus = components['schemas']['SyncStatus']

export type EditorStatus = CampaignEditor['editor_status']
