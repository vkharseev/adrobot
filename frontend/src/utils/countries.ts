/**
 * Справочник GEO-кодов ISO 3166-1 alpha-2.
 *
 * Keitaro не предоставляет API со списком стран, поэтому используется
 * официальный международный стандарт двухбуквенных кодов. Русские названия
 * строятся встроенным браузерным API Intl.DisplayNames без внешних данных.
 */

export interface CountryOption {
  /** Двухбуквенный код ISO 3166-1 alpha-2. */
  code: string
  /** Название страны на русском языке. */
  name: string
}

// Действующие коды ISO 3166-1 alpha-2 (актуальны на 2024-02-29).
const ISO_COUNTRY_CODES: readonly string[] = [
  'AD', 'AE', 'AF', 'AG', 'AI', 'AL', 'AM', 'AO', 'AQ', 'AR', 'AS', 'AT',
  'AU', 'AW', 'AX', 'AZ', 'BA', 'BB', 'BD', 'BE', 'BF', 'BG', 'BH', 'BI',
  'BJ', 'BL', 'BM', 'BN', 'BO', 'BQ', 'BR', 'BS', 'BT', 'BV', 'BW', 'BY',
  'BZ', 'CA', 'CC', 'CD', 'CF', 'CG', 'CH', 'CI', 'CK', 'CL', 'CM', 'CN',
  'CO', 'CR', 'CU', 'CV', 'CW', 'CX', 'CY', 'CZ', 'DE', 'DJ', 'DK', 'DM',
  'DO', 'DZ', 'EC', 'EE', 'EG', 'EH', 'ER', 'ES', 'ET', 'FI', 'FJ', 'FK',
  'FM', 'FO', 'FR', 'GA', 'GB', 'GD', 'GE', 'GF', 'GG', 'GH', 'GI', 'GL',
  'GM', 'GN', 'GP', 'GQ', 'GR', 'GS', 'GT', 'GU', 'GW', 'GY', 'HK', 'HM',
  'HN', 'HR', 'HT', 'HU', 'ID', 'IE', 'IL', 'IM', 'IN', 'IO', 'IQ', 'IR',
  'IS', 'IT', 'JE', 'JM', 'JO', 'JP', 'KE', 'KG', 'KH', 'KI', 'KM', 'KN',
  'KP', 'KR', 'KW', 'KY', 'KZ', 'LA', 'LB', 'LC', 'LI', 'LK', 'LR', 'LS',
  'LT', 'LU', 'LV', 'LY', 'MA', 'MC', 'MD', 'ME', 'MF', 'MG', 'MH', 'MK',
  'ML', 'MM', 'MN', 'MO', 'MP', 'MQ', 'MR', 'MS', 'MT', 'MU', 'MV', 'MW',
  'MX', 'MY', 'MZ', 'NA', 'NC', 'NE', 'NF', 'NG', 'NI', 'NL', 'NO', 'NP',
  'NR', 'NU', 'NZ', 'OM', 'PA', 'PE', 'PF', 'PG', 'PH', 'PK', 'PL', 'PM',
  'PN', 'PR', 'PS', 'PT', 'PW', 'PY', 'QA', 'RE', 'RO', 'RS', 'RU', 'RW',
  'SA', 'SB', 'SC', 'SD', 'SE', 'SG', 'SH', 'SI', 'SJ', 'SK', 'SL', 'SM',
  'SN', 'SO', 'SR', 'SS', 'ST', 'SV', 'SX', 'SY', 'SZ', 'TC', 'TD', 'TF',
  'TG', 'TH', 'TJ', 'TK', 'TL', 'TM', 'TN', 'TO', 'TR', 'TT', 'TV', 'TW',
  'TZ', 'UA', 'UG', 'UM', 'US', 'UY', 'UZ', 'VA', 'VC', 'VE', 'VG', 'VI',
  'VN', 'VU', 'WF', 'WS', 'YE', 'YT', 'ZA', 'ZM', 'ZW',
]

let cachedOptions: CountryOption[] | null = null

function createRegionDisplayNames(): Intl.DisplayNames | null {
  try {
    return new Intl.DisplayNames(['ru'], { type: 'region' })
  } catch {
    return null
  }
}

/** Вернуть полный справочник стран, отсортированный по русскому названию. */
export function getCountryOptions(): CountryOption[] {
  if (cachedOptions === null) {
    const displayNames = createRegionDisplayNames()
    cachedOptions = ISO_COUNTRY_CODES.map((code) => ({
      code,
      name: displayNames?.of(code) ?? code,
    })).sort((left, right) => left.name.localeCompare(right.name, 'ru'))
  }
  return cachedOptions
}

/** Найти страну по коду без учёта регистра. */
export function findCountryByCode(code: string): CountryOption | undefined {
  const normalized = code.trim().toUpperCase()
  return getCountryOptions().find((country) => country.code === normalized)
}

/** Отфильтровать страны по коду или названию; пустой запрос возвращает все. */
export function filterCountries(query: string): CountryOption[] {
  const needle = query.trim().toLocaleLowerCase('ru')
  if (!needle) {
    return getCountryOptions()
  }
  return getCountryOptions().filter(
    (country) =>
      country.code.toLocaleLowerCase('ru').includes(needle) ||
      country.name.toLocaleLowerCase('ru').includes(needle),
  )
}

/** Форматировать страну для поля и списка: `AU — Австралия`. */
export function formatCountryLabel(country: CountryOption): string {
  return `${country.code} — ${country.name}`
}
