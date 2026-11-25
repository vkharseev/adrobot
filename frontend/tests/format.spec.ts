import { describe, expect, it } from 'vitest'

import {
  formatCountryFilter,
  formatFilterSummary,
  formatWeight,
} from '../src/utils/format'

describe('formatWeight', () => {
  it('formats integers without decimals', () => {
    expect(formatWeight(25)).toBe('25%')
    expect(formatWeight(100)).toBe('100%')
    expect(formatWeight(0)).toBe('0%')
  })

  it('rounds to two decimals and strips trailing zeros', () => {
    expect(formatWeight(33.3334)).toBe('33.33%')
    expect(formatWeight(33.33)).toBe('33.33%')
  })
})

describe('filter formatting', () => {
  const filters = [{ name: 'country', mode: 'accept', payload: ['AU'] }]

  it('formats country filter', () => {
    expect(formatCountryFilter(filters)).toBe('Страны принимает: AU')
  })

  it('formats filter summary', () => {
    expect(formatFilterSummary(filters)).toBe('country accept: AU')
    expect(formatFilterSummary([])).toBe('Без фильтров')
  })
})
