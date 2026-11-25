const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '/api').replace(/\/$/, '')

type JsonRecord = Record<string, unknown>

export class ApiError extends Error {
  readonly status: number
  readonly details: string[]
  readonly payload: unknown

  constructor(status: number, message: string, details: string[] = [], payload: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.details = details
    this.payload = payload
  }
}

function isRecord(value: unknown): value is JsonRecord {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function formatValidationDetails(payload: unknown): string[] {
  if (!isRecord(payload) || !Array.isArray(payload.detail)) {
    return []
  }
  return payload.detail.flatMap((item) => {
    if (!isRecord(item) || typeof item.msg !== 'string') {
      return []
    }
    const location = Array.isArray(item.loc)
      ? item.loc.filter((part) => part !== 'body').map(String).join('.')
      : ''
    return [location ? `${location}: ${item.msg}` : item.msg]
  })
}

function extractMessage(payload: unknown, status: number): string {
  if (isRecord(payload) && typeof payload.detail === 'string') {
    return payload.detail
  }
  if (status === 0) {
    return 'Backend недоступен. Проверьте соединение.'
  }
  if (status === 404) {
    return 'Кампания, поток или Offer не найден.'
  }
  if (status === 409) {
    return 'Операция конфликтует с текущим состоянием данных.'
  }
  if (status === 422) {
    return 'Проверьте заполнение полей.'
  }
  if (status === 502 || status === 503 || status === 504) {
    return 'Ошибка при обращении к Keitaro.'
  }
  if (status >= 500) {
    return 'Внутренняя ошибка Backend.'
  }
  return `Backend вернул HTTP ${status}.`
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (options.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers })
  } catch (error) {
    throw new ApiError(0, extractMessage(null, 0), [], error)
  }

  if (!response.ok) {
    let payload: unknown = null
    try {
      payload = await response.json()
    } catch {
      payload = null
    }
    const details = formatValidationDetails(payload)
    throw new ApiError(
      response.status,
      extractMessage(payload, response.status),
      details,
      payload,
    )
  }

  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}
