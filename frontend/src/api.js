const RAW_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
export const API_BASE_URL = RAW_BASE.replace(/\/+$/, '')

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function requestJson(path, options = {}) {
  const url = `${API_BASE_URL}${path}`
  let response
  try {
    response = await fetch(url, options)
  } catch (err) {
    throw new ApiError(
      err?.message || 'Cannot reach DawaSetu backend server.',
      0,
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

export function scanMedicinePhoto(file) {
  const formData = new FormData()
  formData.append('photo', file)
  return requestJson('/scan', {
    method: 'POST',
    body: formData,
  })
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
