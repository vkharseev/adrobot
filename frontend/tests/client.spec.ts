import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiRequest } from '../src/api/client'

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('apiRequest', () => {
  it('returns parsed JSON for a successful request', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { ok: true }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(apiRequest<{ ok: boolean }>('/campaigns')).resolves.toEqual({
      ok: true,
    })
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/campaigns',
      expect.objectContaining({
        headers: expect.any(Headers),
      }),
    )
  })

  it('throws ApiError with backend detail', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse(409, { detail: 'Offer уже добавлен' })),
    )

    await expect(apiRequest('/campaigns')).rejects.toMatchObject({
      name: 'ApiError',
      status: 409,
      message: 'Offer уже добавлен',
    })
  })

  it('extracts validation details', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(422, {
          detail: [
            { loc: ['body', 'geo_code'], msg: 'String should match pattern' },
          ],
        }),
      ),
    )

    await expect(apiRequest('/campaigns')).rejects.toMatchObject({
      status: 422,
      details: ['geo_code: String should match pattern'],
    })
  })

  it('maps network errors to status 0', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))

    const error = await apiRequest('/campaigns').catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(0)
    expect((error as ApiError).message).toContain('Backend недоступен')
  })
})
