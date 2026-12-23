import { useState } from 'react'
import { Icon } from '../components/Icons'
import { useAuth } from '../context/AuthContext'

export function AuthPage() {
  const { login, register, sessionMessage, clearSessionMessage } = useAuth()
  const [mode, setMode] = useState('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const switchMode = (next) => {
    setMode(next)
    setError('')
    setSuccess('')
    clearSessionMessage()
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setSuccess('')
    clearSessionMessage()

    const trimmedEmail = email.trim().toLowerCase()
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setError('Please enter a valid email address.')
      return
    }
    if (mode === 'register' && name.trim().length < 2) {
      setError('Please enter your full name (at least 2 characters).')
      return
    }
    if (password.length < (mode === 'register' ? 8 : 1)) {
      setError(
        mode === 'register'
          ? 'Password must be at least 8 characters long.'
          : 'Please enter your password.',
      )
      return
    }

    setSubmitting(true)
    try {
      if (mode === 'login') {
        await login(trimmedEmail, password)
      } else {
        await register(name.trim(), trimmedEmail, password)
        setSuccess('Account created successfully! Please sign in with your new credentials.')
        setMode('login')
        setPassword('')
      }
    } catch (err) {
      setError(err.message || 'Authentication failed. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="auth-brand__logo" aria-hidden="true">
            <Icon name="leaf" size={24} />
          </span>
          <div>
            <h1 className="auth-brand__name">NutriSafe</h1>
            <p className="auth-brand__sub">Allergy-Aware Nutrition &amp; Review Portal</p>
          </div>
        </div>

        <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'login'}
            className={`auth-tab ${mode === 'login' ? 'auth-tab--active' : ''}`}
            onClick={() => switchMode('login')}
          >
            Sign In
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'register'}
            className={`auth-tab ${mode === 'register' ? 'auth-tab--active' : ''}`}
            onClick={() => switchMode('register')}
          >
            Create Account
          </button>
        </div>

        {sessionMessage && <div className="banner banner--warn" style={{ marginBottom: 14 }}>{sessionMessage}</div>}
        {error && <div className="banner banner--error" role="alert" style={{ marginBottom: 14 }}>{error}</div>}
        {success && <div className="banner banner--safe" style={{ marginBottom: 14 }}>{success}</div>}

        <form className="form-stack" onSubmit={handleSubmit} noValidate>
          {mode === 'register' && (
            <div className="form-field">
              <label htmlFor="auth-name" className="form-label">Full Name</label>
              <input
                id="auth-name"
                type="text"
                className="form-input"
                placeholder="e.g. Maya Patel"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                autoComplete="name"
              />
            </div>
          )}

          <div className="form-field">
            <label htmlFor="auth-email" className="form-label">Email Address</label>
            <input
              id="auth-email"
              type="email"
              className="form-input"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </div>

          <div className="form-field">
            <label htmlFor="auth-password" className="form-label">Password</label>
            <input
              id="auth-password"
              type="password"
              className="form-input"
              placeholder={mode === 'register' ? 'At least 8 characters' : 'Enter password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            />
          </div>

          <button type="submit" className="btn btn--primary" disabled={submitting}>
            {submitting
              ? mode === 'login'
                ? 'Signing in...'
                : 'Creating account...'
              : mode === 'login'
                ? 'Sign In'
                : 'Register Client Account'}
          </button>
        </form>

        <p className="form-hint" style={{ marginTop: 18 }}>
          New public registrations create a <strong>Client</strong> account. Trainer / dietitian
          accounts are provisioned securely by the portal administrator. All AI-generated meal
          drafts require professional review.
        </p>
      </div>
    </div>
  )
}
