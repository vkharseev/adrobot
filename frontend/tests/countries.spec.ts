import { describe, expect, it } from 'vitest'

import {
  filterCountries,
  findCountryByCode,
  formatCountryLabel,
  getCountryOptions,
} from '../src/utils/countries'

describe('справочник стран ISO 3166-1 alpha-2', () => {
  it('содержит уникальные двухбуквенные коды', () => {
    const countries = getCountryOptions()
    const codes = countries.map((country) => country.code)

    expect(countries).toHaveLength(249)
    expect(new Set(codes).size).toBe(codes.length)
    for (const code of codes) {
      expect(code).toMatch(/^[A-Z]{2}$/)
    }
  })

  it('возвращает русские названия известных стран', () => {
    expect(findCountryByCode('au')).toEqual({ code: 'AU', name: 'Австралия' })
    expect(findCountryByCode('DE')?.name).toBe('Германия')
    expect(findCountryByCode('ZZ')).toBeUndefined()
  })

  it('фильтрует по коду и названию', () => {
    expect(filterCountries('AU').map((country) => country.code)).toContain('AU')
    expect(filterCountries('австрал').map((country) => country.code)).toEqual(['AU'])
    expect(filterCountries('')).toHaveLength(getCountryOptions().length)
  })

  it('форматирует подпись страны', () => {
    expect(formatCountryLabel({ code: 'AU', name: 'Австралия' })).toBe(
      'AU — Австралия',
    )
  })
})
