import { apiRequest } from './client'
import type { Offer } from './types'

export function searchOffers(search?: string): Promise<Offer[]> {
  const query = search?.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''
  return apiRequest<Offer[]>(`/offers${query}`)
}

export function getOffer(offerId: number): Promise<Offer> {
  return apiRequest<Offer>(`/offers/${offerId}`)
}
