const CONFIGURED_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim()
const RAW_BASE = CONFIGURED_BASE || (import.meta.env.DEV ? '/api' : '')
export const API_BASE_URL = RAW_BASE.replace(/\/+$/, '')
export const API_CONFIG_ERROR = !API_BASE_URL
  ? 'Configuration error: VITE_API_BASE_URL is missing. Set VITE_API_BASE_URL to the backend API URL and redeploy.'
  : ''

export class ApiError extends Error {
  constructor(message, status = 0, isNetworkError = false) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.isNetworkError = isNetworkError
  }
}

async function requestJson(path, options = {}) {
  if (!API_BASE_URL) {
    throw new ApiError(API_CONFIG_ERROR, 0, false)
  }

  const url = `${API_BASE_URL}${path}`
  let response
  try {
    response = await fetch(url, options)
  } catch {
    throw new ApiError(
      'Cannot connect to the DawaSetu backend server. Make sure the backend server is reachable and try again.',
      0,
      true,
    )
  }

  let data = null
  try {
    data = await response.json()
  } catch {
    data = null
  }

  if (!response.ok) {
    const detail =
      data && typeof data.detail === 'string'
        ? data.detail
        : `Server error (${response.status})`
    throw new ApiError(detail, response.status)
  }

  return data
}

export function getHealth() {
  return requestJson('/health')
}

export function searchMedicines(query) {
  const params = new URLSearchParams({ q: query })
  return requestJson(`/search?${params.toString()}`)
}

function postPhoto(path, file) {
  const formData = new FormData()
  formData.append('photo', file)
  return requestJson(path, {
    method: 'POST',
    body: formData,
  })
}

export function scanMedicinePhoto(file) {
  return postPhoto('/scan', file)
}

export function scanPrescriptionPhoto(file) {
  return postPhoto('/scan-prescription', file)
}

export function getMedicineResult(brandId, { tabletsPerMonth = 30, lang = 'kn' } = {}) {
  const params = new URLSearchParams({
    tablets_per_month: String(tabletsPerMonth),
    lang,
  })
  return requestJson(`/result/${encodeURIComponent(brandId)}?${params.toString()}`)
}

export function calculateMonthlySavingsTotal(items, lang = 'kn') {
  return requestJson('/savings-total', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ items, lang }),
  })
}

export function searchKendras(area = '') {
  const params = new URLSearchParams()
  if (area.trim()) {
    params.set('area', area.trim())
  }
  const qs = params.toString()
  return requestJson(qs ? `/kendras?${qs}` : '/kendras')
}

export function checkExpiryDate(expiryDate) {
  return requestJson('/expiry-check', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ expiry_date: expiryDate }),
  })
}
