import type { Stream } from '../api/types'

export function formatWeight(weight: number): string {
  const rounded = Math.round(weight * 100) / 100
  const text = Number.isInteger(rounded)
    ? String(rounded)
    : rounded.toFixed(2).replace(/0+$/, '').replace(/\.$/, '')
  return `${text}%`
}

export function formatWeightTitle(weight: number): string {
  return `${weight.toFixed(4).replace(/0+$/, '').replace(/\.$/, '')}%`
}

export function formatDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return new Intl.DateTimeFormat('ru-RU', {
    dateStyle: 'short',
    timeStyle: 'short',
  }).format(date)
}

export function formatOfferLabel(offerId: number, name: string | null): string {
  return name ? `[${offerId}] ${name}` : `[${offerId}]`
}

export function formatFilterSummary(filters: Stream['filters']): string {
  if (!filters || filters.length === 0) {
    return 'Без фильтров'
  }
  return filters
    .map((filter) => {
      const name = typeof filter.name === 'string' ? filter.name : 'filter'
      const mode = typeof filter.mode === 'string' ? filter.mode : ''
      const payload = Array.isArray(filter.payload) ? filter.payload.join(', ') : ''
      return `${name} ${mode}${payload ? `: ${payload}` : ''}`.trim()
    })
    .join('; ')
}

export function formatActionPayload(
  payload: string | Record<string, unknown> | null,
): string {
  if (payload === null) {
    return '—'
  }
  if (typeof payload === 'string') {
    return payload
  }
  return JSON.stringify(payload)
}

export function formatCountryFilter(filters: Stream['filters']): string {
  if (!filters) {
    return '—'
  }
  for (const filter of filters) {
    if (filter.name === 'country' && Array.isArray(filter.payload)) {
      const mode = filter.mode === 'reject' ? 'не принимает' : 'принимает'
      return `Страны ${mode}: ${filter.payload.join(', ')}`
    }
  }
  return '—'
}
