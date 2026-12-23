import assert from 'node:assert/strict'
import test from 'node:test'
import {
  ApiError,
  DEFAULT_REQUEST_TIMEOUT_MS,
  apiRequest,
  normalizeRequestUrl,
  resolveApiBaseUrl,
} from './client.js'

test('development falls back to /api Vite proxy when VITE_API_BASE_URL is unset', () => {
  assert.equal(resolveApiBaseUrl(undefined, false), '/api')
  assert.equal(resolveApiBaseUrl('   ', false), '/api')
})

test('production uses configured VITE_API_BASE_URL and strips trailing slashes', () => {
  assert.equal(
    resolveApiBaseUrl('https://allergy-nutrition-portal.onrender.com///', true),
    'https://allergy-nutrition-portal.onrender.com',
  )
  assert.equal(resolveApiBaseUrl('  http://127.0.0.1:8000/  ', true), 'http://127.0.0.1:8000')
})

test('production throws clearly when VITE_API_BASE_URL is missing', () => {
  assert.throws(
    () => resolveApiBaseUrl('', true),
    /VITE_API_BASE_URL is required in production builds/,
  )
  assert.throws(
    () => resolveApiBaseUrl(undefined, true),
    /VITE_API_BASE_URL is required in production builds/,
  )
})

test('invalid VITE_API_BASE_URL scheme is rejected', () => {
  assert.throws(() => resolveApiBaseUrl('ftp://invalid.example.com', true), /Invalid VITE_API_BASE_URL/)
  assert.throws(() => resolveApiBaseUrl('api.example.com', false), /Invalid VITE_API_BASE_URL/)
})

test('normalizeRequestUrl avoids duplicate and trailing slashes', () => {
  assert.equal(
    normalizeRequestUrl('https://api.example.com///', '///health'),
    'https://api.example.com/health',
  )
  assert.equal(normalizeRequestUrl('/api/', '/auth/me'), '/api/auth/me')
})

test('default timeout accommodates Render free-tier cold start', () => {
  assert.ok(DEFAULT_REQUEST_TIMEOUT_MS >= 60_000)
})

test('apiRequest reports friendly timeout error on AbortError', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = (_url, init) =>
    new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => {
        const err = new Error('aborted')
        err.name = 'AbortError'
        reject(err)
      })
    })
  try {
    await assert.rejects(
      () => apiRequest('/health', { auth: false, timeoutMs: 25, baseUrl: 'https://api.example.com' }),
      (err) => {
        assert.ok(err instanceof ApiError)
        assert.equal(err.status, 408)
        assert.match(err.message, /timed out.*waking up/i)
        return true
      },
    )
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('apiRequest reports friendly network error when server is unreachable', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch')
  }
  try {
    await assert.rejects(
      () => apiRequest('/health', { auth: false, baseUrl: 'https://api.example.com' }),
      (err) => {
        assert.ok(err instanceof ApiError)
        assert.equal(err.status, 0)
        assert.match(err.message, /Unable to reach the server/i)
        return true
      },
    )
  } finally {
    globalThis.fetch = originalFetch
  }
})
