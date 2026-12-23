const API_BASE = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '')
const TOKEN_STORAGE_KEY = 'nutrisafe_access_token'

let onUnauthorizedCallback = null

export function setUnauthorizedHandler(handler) {
  onUnauthorizedCallback = handler
}

export function getStoredToken() {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY)
  } catch {
    return null
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token)
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY)
    }
  } catch {
    // Ignore storage errors (e.g., private mode restrictions)
  }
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
  const { method = 'GET', body, formData, auth = true, headers = {} } = options
  const token = auth ? getStoredToken() : null

  const finalHeaders = { ...headers }
  let finalBody

  if (formData) {
    finalBody = formData
  } else if (body !== undefined) {
    finalHeaders['Content-Type'] = 'application/json'
    finalBody = JSON.stringify(body)
  }

  if (token) {
    finalHeaders.Authorization = `Bearer ${token}`
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers: finalHeaders,
    body: finalBody,
  })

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
    if (response.status === 401 && auth && onUnauthorizedCallback) {
      onUnauthorizedCallback()
    }
    const fallback = response.status === 401 ? 'Session expired. Please sign in again.' : `Request failed (${response.status})`
    throw new ApiError(extractErrorMessage(payload, fallback), response.status, payload)
  }

  return payload
}

export const api = {
  // Auth
  register: (data) => apiRequest('/auth/register', { method: 'POST', body: data, auth: false }),
  login: (email, password) => {
    const form = new URLSearchParams()
    form.set('username', email)
    form.set('password', password)
    return apiRequest('/auth/login', {
      method: 'POST',
      formData: form,
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      auth: false,
    })
  },
  me: () => apiRequest('/auth/me'),

  // Profile
  getProfile: () => apiRequest('/profile'),
  updateProfile: (data) => apiRequest('/profile', { method: 'PUT', body: data }),
  getTargetsHistory: () => apiRequest('/profile/targets/history'),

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
  selectPlanOption: (id, selected_plan_index) =>
    apiRequest(`/recommendations/${id}/select-option`, { method: 'POST', body: { selected_plan_index } }),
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
  getTrainerReviews: (status) =>
    apiRequest(status && status !== 'All' ? `/trainer/reviews?status=${encodeURIComponent(status)}` : '/trainer/reviews'),
  reviewPlan: (planId, action, comment) =>
    apiRequest(`/trainer/plans/${planId}/review`, { method: 'POST', body: { action, comment } }),
  getTrainerPlanAudit: (planId) => apiRequest(`/trainer/plans/${planId}/audit`),
}
