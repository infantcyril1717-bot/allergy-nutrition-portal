import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { Icon } from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import {
  engineBadgeClass,
  formatBound,
  formatDateTime,
  getInitials,
  reviewBadgeClass,
} from '../utils/formatters'
import './SubPages.css'

export function LiveProfilePage({ onDataChange }) {
  const { profile, refreshProfile } = useAuth()
  const isClient = profile?.role === 'client'

  const [form, setForm] = useState(() => ({
    name: profile?.name || '',
    diet: profile?.diet || 'vegetarian',
    age: profile?.age ?? '',
    height_cm: profile?.height_cm ?? '',
    weight_kg: profile?.weight_kg ?? '',
    primary_goal: profile?.primary_goal || '',
    emergency_contact: profile?.emergency_contact || '',
    specialty: profile?.specialty || '',
    preferences: (profile?.preferences || []).join(', '),
  }))

  const [boundHistory, setBoundHistory] = useState([])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    if (!isClient) return
    let active = true
    api
      .getTargetsHistory()
      .then((rows) => {
        if (active) setBoundHistory(rows || [])
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [isClient, profile?.targets_version])

  const handleSaveProfile = async (event) => {
    event.preventDefault()
    setError('')
    setSuccess('')
    setSaving(true)
    try {
      await api.updateProfile({
        name: form.name.trim(),
        diet: form.diet,
        age: form.age === '' ? null : Number(form.age),
        height_cm: form.height_cm === '' ? null : Number(form.height_cm),
        weight_kg: form.weight_kg === '' ? null : Number(form.weight_kg),
        primary_goal: form.primary_goal.trim() || null,
        emergency_contact: form.emergency_contact.trim() || null,
        specialty: isClient ? undefined : form.specialty.trim() || null,
        preferences: form.preferences
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
      })
      await refreshProfile()
      if (onDataChange) onDataChange()
      setSuccess('Profile updated.')
    } catch (err) {
      setError(err.message || 'Failed to update profile.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">My Profile</h1>
        <p className="subpage__subtitle">
          Account details, dietary preferences, nutrition bounds, and care team assignment
        </p>
      </div>

      {error && <div className="banner banner--error" role="alert">{error}</div>}
      {success && <div className="banner banner--safe">{success}</div>}

      <section className="card profile-hero">
        <span className="profile-hero__avatar">{getInitials(profile?.name)}</span>
        <div>
          <h2 className="profile-hero__name">{profile?.name}</h2>
          <p className="profile-hero__meta">
            {profile?.role === 'trainer' ? 'Trainer / Registered Dietitian' : 'Client Member'} · {profile?.email}
          </p>
        </div>
        <span className="badge badge--safe profile-hero__badge">
          {profile?.is_active ? 'Active Account' : 'Inactive'}
        </span>
      </section>

      <div className="subpage__grid-2">
        <section className="card info-card">
          <h3 className="info-card__title">Personal Details</h3>
          <form className="form-stack" onSubmit={handleSaveProfile}>
            <div className="form-field">
              <label className="form-label" htmlFor="prof-name">Full Name</label>
              <input id="prof-name" className="form-input" value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} required />
            </div>
            {isClient ? (
              <>
                <div className="form-grid">
                  <div className="form-field">
                    <label className="form-label" htmlFor="prof-diet">Diet Type (engine input)</label>
                    <select id="prof-diet" className="form-select" value={form.diet} onChange={(e) => setForm((f) => ({ ...f, diet: e.target.value }))}>
                      <option value="vegan">Vegan</option>
                      <option value="vegetarian">Vegetarian</option>
                      <option value="omnivore">Omnivore</option>
                    </select>
                  </div>
                  <div className="form-field">
                    <label className="form-label" htmlFor="prof-age">Age (18+)</label>
                    <input id="prof-age" type="number" min="18" max="120" className="form-input" value={form.age} onChange={(e) => setForm((f) => ({ ...f, age: e.target.value }))} />
                  </div>
                  <div className="form-field">
                    <label className="form-label" htmlFor="prof-height">Height (cm)</label>
                    <input id="prof-height" type="number" step="0.1" className="form-input" value={form.height_cm} onChange={(e) => setForm((f) => ({ ...f, height_cm: e.target.value }))} />
                  </div>
                  <div className="form-field">
                    <label className="form-label" htmlFor="prof-weight">Weight (kg)</label>
                    <input id="prof-weight" type="number" step="0.1" className="form-input" value={form.weight_kg} onChange={(e) => setForm((f) => ({ ...f, weight_kg: e.target.value }))} />
                  </div>
                </div>
                <div className="form-field">
                  <label className="form-label" htmlFor="prof-prefs">Meal Preferences (comma-separated tags)</label>
                  <input id="prof-prefs" className="form-input" placeholder="e.g. fruit, legumes, toast" value={form.preferences} onChange={(e) => setForm((f) => ({ ...f, preferences: e.target.value }))} />
                </div>
                <div className="form-field">
                  <label className="form-label" htmlFor="prof-goal">Primary Goal</label>
                  <input id="prof-goal" className="form-input" value={form.primary_goal} onChange={(e) => setForm((f) => ({ ...f, primary_goal: e.target.value }))} />
                </div>
                <div className="form-field">
                  <label className="form-label" htmlFor="prof-emergency">Emergency Contact</label>
                  <input id="prof-emergency" className="form-input" value={form.emergency_contact} onChange={(e) => setForm((f) => ({ ...f, emergency_contact: e.target.value }))} />
                </div>
              </>
            ) : (
              <div className="form-field">
                <label className="form-label" htmlFor="prof-specialty">Clinical Specialty</label>
                <input id="prof-specialty" className="form-input" placeholder="e.g. Allergy & Clinical Dietetics" value={form.specialty} onChange={(e) => setForm((f) => ({ ...f, specialty: e.target.value }))} />
              </div>
            )}
            <button type="submit" className="btn btn--primary" disabled={saving}>
              {saving ? 'Saving...' : 'Save Profile'}
            </button>
          </form>
        </section>

        {isClient ? (
          <div className="form-stack">
            <section className="card info-card">
              <h3 className="info-card__title">Assigned Trainer</h3>
              {profile?.assigned_trainer ? (
                <dl className="detail-list">
                  <div className="detail-list__row"><dt>Name</dt><dd>{profile.assigned_trainer.name}</dd></div>
                  <div className="detail-list__row"><dt>Email</dt><dd>{profile.assigned_trainer.email}</dd></div>
                  <div className="detail-list__row"><dt>Specialty</dt><dd>{profile.assigned_trainer.specialty || 'Nutrition & Review'}</dd></div>
                </dl>
              ) : (
                <p className="form-hint">
                  No trainer assigned yet. Share your registered email (<strong>{profile?.email}</strong>)
                  with your trainer so they can assign you in their dashboard.
                </p>
              )}
            </section>

            <section className="card info-card">
              <div className="review-card__top">
                <h3 className="info-card__title">Daily Nutrition Bounds (Read-Only)</h3>
                {profile?.targets_version && (
                  <span className="badge badge--safe">Version {profile.targets_version}</span>
                )}
              </div>
              <p className="form-hint">
                Configured exclusively by your assigned trainer and used directly as{' '}
                <code>daily_bounds</code> in the AI/ML engine. No clinical values are invented automatically.
              </p>
              {profile?.daily_bounds && Object.keys(profile.daily_bounds).length > 0 ? (
                <dl className="detail-list">
                  <div className="detail-list__row">
                    <dt>Calories</dt>
                    <dd>{formatBound(profile.daily_bounds.kcal, 'kcal')}</dd>
                  </div>
                  <div className="detail-list__row">
                    <dt>Protein</dt>
                    <dd>{formatBound(profile.daily_bounds.protein_g, 'g')}</dd>
                  </div>
                  <div className="detail-list__row">
                    <dt>Carbohydrates</dt>
                    <dd>{formatBound(profile.daily_bounds.carbs_g, 'g')}</dd>
                  </div>
                  <div className="detail-list__row">
                    <dt>Fat</dt>
                    <dd>{formatBound(profile.daily_bounds.fat_g, 'g')}</dd>
                  </div>
                  <div className="detail-list__row">
                    <dt>Source / Updated</dt>
                    <dd>
                      {profile.targets_source || 'trainer_professional'} ·{' '}
                      {formatDateTime(profile.targets_updated_at)}
                    </dd>
                  </div>
                </dl>
              ) : (
                <div className="banner banner--info">
                  <span>
                    No nutrition bounds configured yet. Your assigned trainer must set your daily
                    bounds before AI/ML meal plans can be generated.
                  </span>
                </div>
              )}

              {boundHistory.length > 0 && (
                <div>
                  <h4 className="form-label" style={{ marginBottom: 8 }}>
                    Bound Version History ({boundHistory.length})
                  </h4>
                  <div className="audit-timeline">
                    {boundHistory.map((entry) => (
                      <div key={entry.id} className="audit-item">
                        <span className="audit-item__head">
                          v{entry.version} — {entry.updated_by_name} ({entry.updated_by_role})
                        </span>
                        <span>
                          {Object.entries(entry.daily_bounds)
                            .map(([k, v]) => `${k}: ${formatBound(v)}`)
                            .join(' · ')}
                        </span>
                        {entry.note && <span className="form-hint">Note: {entry.note}</span>}
                        <span className="audit-item__meta">
                          {formatDateTime(entry.created_at)}
                          {entry.stale_plans_flagged > 0
                            ? ` · ${entry.stale_plans_flagged} plan(s) flagged stale`
                            : ''}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          </div>
        ) : (
          <section className="card info-card">
            <h3 className="info-card__title">Trainer Account Security</h3>
            <p className="form-hint">
              You can only view records and approve plans for clients explicitly assigned to your account.
              Client nutrition plans blocked by allergy screening (<code>NO_ELIGIBLE_OPTION</code>) cannot
              be approved on the server.
            </p>
          </section>
        )}
      </div>
    </div>
  )
}

export function LiveFoodCataloguePage({ searchQuery = '' }) {
  const [tab, setTab] = useState('usda') // 'usda' | 'meals' | 'ingredients'
  const [usdaQuery, setUsdaQuery] = useState('')
  const [usdaResults, setUsdaResults] = useState([])
  const [totalUsda, setTotalUsda] = useState(0)
  const [catalogue, setCatalogue] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function loadCat() {
      setLoading(true)
      try {
        const cat = await api.getCatalogue()
        if (active) {
          setCatalogue(cat)
          setTotalUsda(cat.total_usda_foods || 0)
        }
      } catch (err) {
        if (active) setError(err.message || 'Failed to load catalogue.')
      } finally {
        if (active) setLoading(false)
      }
    }
    loadCat()
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (tab !== 'usda') return
    let active = true
    const effective = usdaQuery || searchQuery
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.searchFoods(effective, 40)
        if (active) {
          setUsdaResults(res.results || [])
          setTotalUsda(res.total_dataset_foods || 0)
        }
      } catch (err) {
        if (active) setError(err.message || 'Failed to search USDA foods.')
      }
    }, 220)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [tab, usdaQuery, searchQuery])

  return (
    <div className="subpage">
      <div className="subpage__header subpage__header--row">
        <div>
          <h1 className="subpage__title">Food Catalogue</h1>
          <p className="subpage__subtitle">
            Browse {totalUsda.toLocaleString()} offline USDA SR Legacy foods and the AI/ML engine&apos;s 19 ingredients / 17 meal templates
          </p>
        </div>
        <div className="plans-panel__filters">
          <button type="button" className={`filter-pill ${tab === 'usda' ? 'filter-pill--active' : ''}`} onClick={() => setTab('usda')}>
            USDA Dataset ({totalUsda.toLocaleString()})
          </button>
          <button type="button" className={`filter-pill ${tab === 'meals' ? 'filter-pill--active' : ''}`} onClick={() => setTab('meals')}>
            Meal Templates ({catalogue?.meals?.length || 17})
          </button>
          <button type="button" className={`filter-pill ${tab === 'ingredients' ? 'filter-pill--active' : ''}`} onClick={() => setTab('ingredients')}>
            Mapped Ingredients ({catalogue?.ingredients?.length || 19})
          </button>
        </div>
      </div>

      {error && <div className="banner banner--error">{error}</div>}
      {catalogue?.coverage && (
        <div className="subpage__grid-2">
          <div className="card info-card">
            <div className="review-card__top">
              <h2 className="info-card__title">Daily Food Logging Dataset</h2>
              <span className="badge badge--neutral">Logging Only</span>
            </div>
            <p className="form-hint">
              <strong>{catalogue.coverage.daily_logging_dataset.count.toLocaleString()}</strong> offline foods (
              {catalogue.coverage.daily_logging_dataset.name}).{' '}
              {catalogue.coverage.daily_logging_dataset.purpose}
            </p>
          </div>
          <div className="card info-card">
            <div className="review-card__top">
              <h2 className="info-card__title">AI/ML Recommendation Catalogue</h2>
              <span className="badge badge--safe">Planner Eligible</span>
            </div>
            <p className="form-hint">
              <strong>{catalogue.coverage.recommendation_engine.mapped_ingredients_count}</strong> mapped ingredients ·{' '}
              <strong>{catalogue.coverage.recommendation_engine.meal_templates_count}</strong> fixed meal templates (
              {catalogue.coverage.recommendation_engine.eligible_templates_count} eligible,{' '}
              {catalogue.coverage.recommendation_engine.blocked_templates_count} blocked for your profile).
            </p>
          </div>
        </div>
      )}
      {catalogue?.note && <div className="banner banner--info">{catalogue.note}</div>}

      {tab === 'usda' && (
        <section className="card info-card">
          <input
            type="search"
            className="form-input"
            placeholder="Search 7,793 USDA SR Legacy foods by name or FDC ID (e.g. oats, lentils, salmon, 173944)..."
            value={usdaQuery}
            onChange={(e) => setUsdaQuery(e.target.value)}
          />
          <div className="food-grid">
            {usdaResults.map((food) => (
              <article key={food.fdc_id} className="card food-card">
                <div className="food-card__top">
                  <span className="food-card__category">FDC:{food.fdc_id}</span>
                  <span className="badge badge--neutral">Per 100g</span>
                </div>
                <h2 className="food-card__name">{food.description}</h2>
                <p className="food-card__macros">
                  {food.per_100g.kcal} kcal · P {food.per_100g.protein_g}g · C {food.per_100g.carbs_g}g · F {food.per_100g.fat_g}g
                </p>
              </article>
            ))}
          </div>
        </section>
      )}

      {tab === 'meals' && (
        loading ? <div className="card loading-state">Loading meal templates...</div> : (
          <div className="food-grid">
            {(catalogue?.meals || []).map((meal) => (
              <article key={meal.id} className="card food-card">
                <div className="food-card__top">
                  <span className="food-card__category">{meal.slot}</span>
                  <span className={`badge ${meal.eligible ? 'badge--safe' : 'badge--danger'}`}>
                    {meal.eligible ? 'Eligible (Review Req.)' : 'Blocked'}
                  </span>
                </div>
                <h2 className="food-card__name">{meal.name}</h2>
                <p className="food-card__note">ID: <code>{meal.id}</code> · Tags: {meal.tags.join(', ')}</p>
                {meal.nutrients && (
                  <p className="food-card__macros">
                    {meal.nutrients.kcal} kcal · P {meal.nutrients.protein_g}g · C {meal.nutrients.carbs_g}g · F {meal.nutrients.fat_g}g
                  </p>
                )}
                {!meal.eligible && meal.issues?.length > 0 && (
                  <p className="food-card__note" style={{ color: 'var(--status-danger-text)' }}>
                    {meal.issues.slice(0, 3).join('; ')}
                    {meal.issues.length > 3 ? ` (+${meal.issues.length - 3} more)` : ''}
                  </p>
                )}
              </article>
            ))}
          </div>
        )
      )}

      {tab === 'ingredients' && (
        loading ? <div className="card loading-state">Loading mapped ingredients...</div> : (
          <div className="food-grid">
            {(catalogue?.ingredients || []).map((ing) => (
              <article key={ing.id} className="card food-card">
                <div className="food-card__top">
                  <span className="food-card__category">{ing.diet}</span>
                  <span className={`badge ${ing.safety === 'Avoid' ? 'badge--danger' : ing.safety === 'Caution' ? 'badge--warn' : 'badge--neutral'}`}>
                    {ing.safety}
                  </span>
                </div>
                <h2 className="food-card__name">{ing.name}</h2>
                <p className="food-card__macros">
                  {ing.per_100g.kcal} kcal · P {ing.per_100g.protein_g}g / 100g
                </p>
                <p className="food-card__note">
                  {ing.source_id} · Known contains:{' '}
                  {ing.known_contains.length > 0 ? ing.known_contains.join(', ') : 'none flagged (others unknown)'}
                </p>
              </article>
            ))}
          </div>
        )
      )}
    </div>
  )
}

export function LiveClientReviewsPage() {
  const [plans, setPlans] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      try {
        const rows = await api.getRecommendations()
        if (active) setPlans(rows)
      } catch (err) {
        if (active) setError(err.message || 'Failed to load review status.')
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [])

  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">Professional Review Status</h1>
        <p className="subpage__subtitle">
          Every AI-generated meal plan remains subject to review and approval by your assigned trainer.
        </p>
      </div>

      {error && <div className="banner banner--error">{error}</div>}
      {loading ? (
        <div className="card loading-state">Loading reviews...</div>
      ) : plans.length === 0 ? (
        <div className="card subpage__empty">No meal plans submitted for review yet.</div>
      ) : (
        <div className="review-list">
          {plans.map((p) => (
            <article key={p.id} className="card review-card">
              <div className="review-card__top">
                <div>
                  <h2 className="review-card__reviewer">{p.title}</h2>
                  <p className="review-card__specialty">
                    Reviewer: {p.reviewer_name || 'Pending trainer review'} · Engine:{' '}
                    <span className={`badge ${engineBadgeClass(p.engine_status)}`}>{p.engine_status}</span>
                  </p>
                </div>
                <span className={`badge ${reviewBadgeClass(p.review_status)}`}>{p.review_status}</span>
              </div>
              <p className="review-card__summary">
                {p.reviewer_comment || 'No trainer comments recorded yet.'}
              </p>
              <span className="review-card__date">
                {p.reviewed_at ? `Reviewed ${formatDateTime(p.reviewed_at)}` : `Created ${formatDateTime(p.created_at)}`}
              </span>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}

export function LiveSettingsPage() {
  const { user, logout } = useAuth()
  const [engineInfo, setEngineInfo] = useState(null)
  const [exportMsg, setExportMsg] = useState('')
  const [deletePassword, setDeletePassword] = useState('')
  const [deleteConfirm, setDeleteConfirm] = useState('')
  const [purgeData, setPurgeData] = useState(false)
  const [privacyError, setPrivacyError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.getEngineInfo().then(setEngineInfo).catch(() => {})
  }, [])

  const handleExport = async () => {
    setPrivacyError('')
    setExportMsg('')
    setBusy(true)
    try {
      const data = await api.exportMyData()
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `nutrisafe-export-${user?.id || 'account'}.json`
      a.click()
      URL.revokeObjectURL(url)
      setExportMsg('Downloaded JSON export of your portal records.')
    } catch (err) {
      setPrivacyError(err.message || 'Could not export account data.')
    } finally {
      setBusy(false)
    }
  }

  const handleDeleteAccount = async (event) => {
    event.preventDefault()
    setPrivacyError('')
    setExportMsg('')
    if (deleteConfirm !== 'DELETE MY ACCOUNT') {
      setPrivacyError('Please type DELETE MY ACCOUNT exactly to confirm.')
      return
    }
    setBusy(true)
    try {
      await api.deleteAccount({
        current_password: deletePassword,
        confirmation: deleteConfirm,
        purge_personal_data: purgeData,
      })
      await logout('Your account has been deactivated as requested.')
    } catch (err) {
      setPrivacyError(err.message || 'Could not deactivate account.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">Settings &amp; System Info</h1>
        <p className="subpage__subtitle">Account session, privacy controls, AI/ML engine provenance, and allergy-safety notices</p>
      </div>

      <section className="card info-card settings-card">
        <h2 className="info-card__title">Account Session</h2>
        <dl className="detail-list">
          <div className="detail-list__row"><dt>Signed in as</dt><dd>{user?.name} ({user?.email})</dd></div>
          <div className="detail-list__row"><dt>Role</dt><dd style={{ textTransform: 'capitalize' }}>{user?.role}</dd></div>
          <div className="detail-list__row"><dt>Session Storage</dt><dd>HttpOnly Cookie + CSRF Protection</dd></div>
        </dl>
        <div className="form-actions">
          <button type="button" className="btn btn--danger" onClick={() => logout('')}>
            <Icon name="logOut" size={16} /> Sign Out
          </button>
        </div>
      </section>

      {user?.role === 'client' && (
        <section className="card info-card settings-card">
          <h2 className="info-card__title">Privacy &amp; Data Retention</h2>
          <p className="form-hint">
            Food logs are analysis inputs only and are never used automatically for AI/ML model training.
            Audit records are retained in anonymized form for safety traceability.
          </p>
          {privacyError && <div className="banner banner--error">{privacyError}</div>}
          {exportMsg && <div className="banner banner--safe">{exportMsg}</div>}
          <div className="form-actions">
            <button type="button" className="btn btn--secondary" disabled={busy} onClick={handleExport}>
              Download My Data (JSON)
            </button>
          </div>
          <form className="form-stack" onSubmit={handleDeleteAccount} style={{ marginTop: 12 }}>
            <div className="form-field">
              <label htmlFor="delete-pwd" className="form-label">Current Password</label>
              <input id="delete-pwd" type="password" className="form-input" value={deletePassword} onChange={(e) => setDeletePassword(e.target.value)} required />
            </div>
            <div className="form-field">
              <label htmlFor="delete-confirm" className="form-label">Type <code>DELETE MY ACCOUNT</code> to confirm deactivation</label>
              <input id="delete-confirm" type="text" className="form-input" value={deleteConfirm} onChange={(e) => setDeleteConfirm(e.target.value)} required />
            </div>
            <label className="form-hint" style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <input type="checkbox" checked={purgeData} onChange={(e) => setPurgeData(e.target.checked)} />
              Also anonymize my profile and delete my food logs and allergy records
            </label>
            <button type="submit" className="btn btn--danger" disabled={busy}>
              Deactivate Account
            </button>
          </form>
        </section>
      )}

      {engineInfo && (
        <section className="card info-card settings-card">
          <h2 className="info-card__title">Integrated AI/ML Engine</h2>
          <dl className="detail-list">
            <div className="detail-list__row"><dt>Catalogue Version</dt><dd>{engineInfo.catalogue_version}</dd></div>
            <div className="detail-list__row"><dt>Mapped Ingredients</dt><dd>{engineInfo.mapped_ingredients_count}</dd></div>
            <div className="detail-list__row"><dt>Meal Templates</dt><dd>{engineInfo.meal_templates_count}</dd></div>
            <div className="detail-list__row"><dt>Supported Allergens</dt><dd>{engineInfo.supported_allergens?.join(', ')}</dd></div>
          </dl>
          <ul className="exclusions-list">
            {(engineInfo.safety_limitations || []).map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
