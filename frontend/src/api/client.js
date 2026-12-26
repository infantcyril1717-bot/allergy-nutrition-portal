export const DEFAULT_REQUEST_TIMEOUT_MS = 75_000
const LEGACY_TOKEN_STORAGE_KEY = 'nutrisafe_access_token'
const CSRF_COOKIE_NAME = 'nutrisafe_csrf_token'
const MUTATING_METHODS = new Set(['POST', 'PUT', 'DELETE', 'PATCH'])

export function resolveApiBaseUrl(rawUrl, isProd = false) {
  const trimmed = typeof rawUrl === 'string' ? rawUrl.trim() : ''
  if (trimmed) {
    const normalized = trimmed.replace(/\/+$/, '')
    if (
      !normalized.startsWith('https://') &&
      !normalized.startsWith('http://') &&
      !normalized.startsWith('/')
    ) {
      throw new Error(
        'Invalid VITE_API_BASE_URL. Expected an http(s):// URL or a relative path starting with /.',
      )
    }
    return normalized
  }

  if (isProd) {
    throw new Error(
      'VITE_API_BASE_URL is required in production builds. Configure VITE_API_BASE_URL in your hosting environment (for example, /api or https://allergy-nutrition-portal.onrender.com).',
    )
  }

  return '/api'
}

export function normalizeRequestUrl(baseUrl, path) {
  const cleanBase = String(baseUrl || '').replace(/\/+$/, '')
  const cleanPath = String(path || '').replace(/^\/+/, '')
  return cleanPath ? `${cleanBase}/${cleanPath}` : cleanBase
}

const API_BASE = resolveApiBaseUrl(
  import.meta.env
    ? import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL
    : undefined,
  Boolean(import.meta.env && import.meta.env.PROD),
)

let onUnauthorizedCallback = null
// CSRF token is kept strictly in memory (never in localStorage).
let inMemoryCsrfToken = null

export function setUnauthorizedHandler(handler) {
  onUnauthorizedCallback = handler
}

export function clearLegacyStoredToken() {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.removeItem(LEGACY_TOKEN_STORAGE_KEY)
    }
  } catch {
    // Ignore storage errors (e.g., private mode restrictions)
  }
}

export function setCsrfToken(token) {
  inMemoryCsrfToken = typeof token === 'string' && token.length > 0 ? token : null
}

export function getCsrfToken() {
  if (inMemoryCsrfToken) return inMemoryCsrfToken
  try {
    if (typeof document !== 'undefined' && document.cookie) {
      const prefix = `${CSRF_COOKIE_NAME}=`
      const parts = document.cookie.split(';')
      for (const raw of parts) {
        const trimmed = raw.trim()
        if (trimmed.startsWith(prefix)) {
          return decodeURIComponent(trimmed.slice(prefix.length))
        }
      }
    }
  } catch {
    // Ignore cookie read errors
  }
  return null
}

export class ApiError extends Error {
  constructor(message, status, payload = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

function extractErrorMessage(payload, fallback) {
  if (!payload) return fallback
  if (typeof payload.detail === 'string') return payload.detail
  if (Array.isArray(payload.detail) && payload.detail.length > 0) {
    return payload.detail
      .map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : ''
        return loc ? `${loc}: ${item.msg}` : item.msg
      })
      .join('; ')
  }
  if (typeof payload.message === 'string') return payload.message
  return fallback
}

export async function apiRequest(path, options = {}) {
  const {
    method = 'GET',
    body,
    formData,
    auth = true,
    headers = {},
    timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS,
    baseUrl = API_BASE,
    notifyUnauthorized = true,
  } = options

  const upperMethod = method.toUpperCase()
  const finalHeaders = { ...headers }
  let finalBody

  if (formData) {
    finalBody = formData
  } else if (body !== undefined) {
    finalHeaders['Content-Type'] = 'application/json'
    finalBody = JSON.stringify(body)
  }

  if (MUTATING_METHODS.has(upperMethod)) {
    const csrf = getCsrfToken()
    if (csrf && !finalHeaders['X-CSRF-Token']) {
      finalHeaders['X-CSRF-Token'] = csrf
    }
  }

  const controller = new AbortController()
  const timeoutId =
    timeoutMs > 0 ? globalThis.setTimeout(() => controller.abort(), timeoutMs) : null

  let response
  try {
    response = await fetch(normalizeRequestUrl(baseUrl, path), {
      method: upperMethod,
      headers: finalHeaders,
      body: finalBody,
      credentials: 'include',
      signal: controller.signal,
    })
  } catch (err) {
    if (err && err.name === 'AbortError') {
      throw new ApiError(
        'Request timed out waiting for the server. If the backend is waking up from sleep, please try again in a moment.',
        408,
      )
    }
    throw new ApiError(
      'Unable to reach the server. Please check your connection or verify that the backend API is running.',
      0,
    )
  } finally {
    if (timeoutId !== null) {
      globalThis.clearTimeout(timeoutId)
    }
  }

  if (response.status === 204) {
    return null
  }

  let payload
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    try {
      payload = await response.json()
    } catch {
      payload = null
    }
  } else {
    const text = await response.text()
    payload = text ? { detail: text } : null
  }

  if (!response.ok) {
    if (response.status === 401 && auth && notifyUnauthorized && onUnauthorizedCallback) {
      onUnauthorizedCallback()
    }
    const fallback =
      response.status === 401
        ? 'Session expired. Please sign in again.'
        : `Request failed (${response.status})`
    throw new ApiError(extractErrorMessage(payload, fallback), response.status, payload)
  }

  return payload
}

export const api = {
  // Auth (HttpOnly cookie session + in-memory CSRF token)
  register: (data) => apiRequest('/auth/register', { method: 'POST', body: data, auth: false }),
  login: async (email, password) => {
    const form = new URLSearchParams()
    form.set('username', email)
    form.set('password', password)
    const res = await apiRequest('/auth/login', {
      method: 'POST',
      formData: form,
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      auth: false,
    })
    if (res && res.csrf_token) {
      setCsrfToken(res.csrf_token)
    }
    return res
  },
  getCsrf: async () => {
    const res = await apiRequest('/auth/csrf', { auth: false, notifyUnauthorized: false })
    if (res && res.csrf_token) {
      setCsrfToken(res.csrf_token)
    }
    return res
  },
  logout: async () => {
    try {
      await apiRequest('/auth/logout', { method: 'POST', auth: false, notifyUnauthorized: false })
    } finally {
      setCsrfToken(null)
      clearLegacyStoredToken()
    }
  },
  me: () => apiRequest('/auth/me'),

  // Profile, Audit, Export & Safe Deletion
  getProfile: (options = {}) => apiRequest('/profile', options),
  updateProfile: (data) => apiRequest('/profile', { method: 'PUT', body: data }),
  getTargetsHistory: () => apiRequest('/profile/targets/history'),
  getProfileAudit: () => apiRequest('/profile/audit'),
  exportMyData: () => apiRequest('/profile/data-export'),
  deleteAccount: (data) => apiRequest('/profile/delete-account', { method: 'POST', body: data }),

  // Allergies
  getAllergenVocabulary: () => apiRequest('/allergies/vocabulary', { auth: false }),
  getAllergies: () => apiRequest('/allergies'),
  addAllergy: (data) => apiRequest('/allergies', { method: 'POST', body: data }),
  updateAllergy: (id, data) => apiRequest(`/allergies/${id}`, { method: 'PUT', body: data }),
  deleteAllergy: (id) => apiRequest(`/allergies/${id}`, { method: 'DELETE' }),
  confirmNoAllergies: () => apiRequest('/allergies/confirm-none', { method: 'POST' }),

  // Foods & Catalogue
  getUnits: () => apiRequest('/foods/units'),
  searchFoods: (q, limit = 20) => apiRequest(`/foods/search?q=${encodeURIComponent(q)}&limit=${limit}`),
  getCatalogue: () => apiRequest('/foods/catalogue'),

  // Daily Food Tracking
  getFoodLogs: (date) => apiRequest(date ? `/food-logs?date=${encodeURIComponent(date)}` : '/food-logs'),
  createFoodLog: (data) => apiRequest('/food-logs', { method: 'POST', body: data }),
  updateFoodLog: (id, data) => apiRequest(`/food-logs/${id}`, { method: 'PUT', body: data }),
  deleteFoodLog: (id) => apiRequest(`/food-logs/${id}`, { method: 'DELETE' }),
  getNutritionSummary: (date) =>
    apiRequest(date ? `/nutrition/summary?date=${encodeURIComponent(date)}` : '/nutrition/summary'),

  // AI/ML Recommendations
  getEngineInfo: () => apiRequest('/recommendations/engine-info', { auth: false }),
  getRecommendations: () => apiRequest('/recommendations'),
  getRecommendation: (id) => apiRequest(`/recommendations/${id}`),
  getPlanAudit: (id) => apiRequest(`/recommendations/${id}/audit`),
  generateRecommendation: (data) => apiRequest('/recommendations/generate', { method: 'POST', body: data }),
  selectPlanOption: (id, selected_plan_index, expected_version) =>
    apiRequest(`/recommendations/${id}/select-option`, {
      method: 'POST',
      body: expected_version !== undefined ? { selected_plan_index, expected_version } : { selected_plan_index },
    }),
  replaceMeal: (id, data) => apiRequest(`/recommendations/${id}/replace`, { method: 'POST', body: data }),
  recheckDay: (data) => apiRequest('/recommendations/recheck-day', { method: 'POST', body: data }),
  submitPlan: (id) => apiRequest(`/recommendations/${id}/submit`, { method: 'POST' }),

  // Trainer
  getTrainerClients: () => apiRequest('/trainer/clients'),
  assignClient: (client_email, notes = '') =>
    apiRequest('/trainer/assignments', { method: 'POST', body: { client_email, notes } }),
  unassignClient: (clientId) => apiRequest(`/trainer/assignments/${clientId}`, { method: 'DELETE' }),
  getTrainerClientDetail: (clientId, date) =>
    apiRequest(`/trainer/clients/${clientId}${date ? `?date=${encodeURIComponent(date)}` : ''}`),
  setTrainerClientTargets: (clientId, data) =>
    apiRequest(`/trainer/clients/${clientId}/targets`, { method: 'PUT', body: data }),
  getTrainerClientTargetsHistory: (clientId) =>
    apiRequest(`/trainer/clients/${clientId}/targets/history`),
  getTrainerClientAudit: (clientId) =>
    apiRequest(`/trainer/clients/${clientId}/audit`),
  getTrainerReviews: (status) =>
    apiRequest(status && status !== 'All' ? `/trainer/reviews?status=${encodeURIComponent(status)}` : '/trainer/reviews'),
  reviewPlan: (planId, action, comment, expected_version) =>
    apiRequest(`/trainer/plans/${planId}/review`, {
      method: 'POST',
      body: expected_version !== undefined ? { action, comment, expected_version } : { action, comment },
    }),
  getTrainerPlanAudit: (planId) => apiRequest(`/trainer/plans/${planId}/audit`),
}
