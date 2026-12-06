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

export function getKendraStock(genericId, { lat, lng } = {}) {
  const params = new URLSearchParams()
  if (genericId !== undefined && genericId !== null && String(genericId).trim() !== '') {
    params.set('generic_id', String(genericId))
  }
  if (lat !== undefined && lat !== null && lat !== '') {
    params.set('lat', String(lat))
  }
  if (lng !== undefined && lng !== null && lng !== '') {
    params.set('lng', String(lng))
  }
  const qs = params.toString()
  return requestJson(qs ? `/kendras/stock?${qs}` : '/kendras/stock')
}

export function verifyKendraAdminPin(pin) {
  return requestJson('/kendra-admin/verify', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pin }),
  })
}

export function getGenericsStockForKendra(kendraId, q = '', limit = 100) {
  const params = new URLSearchParams({
    kendra_id: kendraId,
    limit: String(limit),
  })
  if (q && q.trim()) {
    params.set('q', q.trim())
  }
  return requestJson(`/generics/stock?${params.toString()}`)
}

export function addAllKendraStock(kendraId, qty = 10, adminPin = '') {
  return requestJson(`/kendras/${encodeURIComponent(kendraId)}/stock/all`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'x-kendra-admin-pin': adminPin,
    },
    body: JSON.stringify({ qty: Number(qty) }),
  })
}

export function setStock(kendraId, genericIdOrPayload, maybeQty, adminPin = '') {
  const payload =
    typeof genericIdOrPayload === 'object' && genericIdOrPayload !== null
      ? genericIdOrPayload
      : { generic_id: genericIdOrPayload, qty: maybeQty }
  return requestJson(`/kendras/${encodeURIComponent(kendraId)}/stock`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      'x-kendra-admin-pin': adminPin,
    },
    body: JSON.stringify({
      generic_id: payload.generic_id,
      qty: Number(payload.qty),
    }),
  })
}

export function createOrder({ kendra_id, generic_id, qty = 1 }) {
  return requestJson('/orders', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      kendra_id,
      generic_id,
      qty: Number(qty),
    }),
  })
}

export function getOrder(orderId) {
  return requestJson(`/orders/${encodeURIComponent(orderId)}`)
}

export function getKendraOrders(kendraId, adminPin = '') {
  return requestJson(`/kendras/${encodeURIComponent(kendraId)}/orders`, {
    headers: { 'x-kendra-admin-pin': adminPin },
  })
}

export function decideKendraOrder(orderId, action, adminPin = '') {
  return requestJson(`/orders/${encodeURIComponent(orderId)}/decision`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'x-kendra-admin-pin': adminPin,
    },
    body: JSON.stringify({ action }),
  })
}
