import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { Icon } from '../components/Icons'
import { useAuth } from '../context/AuthContext'
import {
  engineBadgeClass,
  formatBound,
  formatDateTime,
  reviewBadgeClass,
} from '../utils/formatters'

function PlanResultDetail({ plan, isHighlighted = false, onRefresh, onPlanCreated, onError, onSuccess }) {
  const [audit, setAudit] = useState([])
  const [showAudit, setShowAudit] = useState(false)
  const [busy, setBusy] = useState(false)
  const [replacing, setReplacing] = useState(false)
  const [replaceSlot, setReplaceSlot] = useState('lunch')
  const [replaceFeedback, setReplaceFeedback] = useState('disliked')

  const result = plan.result_payload || {}
  const options = result.plans || []
  const screenedMap = Object.fromEntries((result.screened_meals || []).map((m) => [m.id, m]))
  const exclusions = result.exclusions || {}
  const exclusionKeys = Object.keys(exclusions)
  const replacement = result.replacement || null
  const firstOptionMealId = replacement && options[0]?.meals ? options[0].meals[replacement.slot] : null
  const firstOptionMealName = firstOptionMealId ? (screenedMap[firstOptionMealId]?.name || firstOptionMealId) : null

  const handleLoadAudit = async () => {
    if (showAudit) {
      setShowAudit(false)
      return
    }
    try {
      const rows = await api.getPlanAudit(plan.id)
      setAudit(rows)
      setShowAudit(true)
    } catch (err) {
      onError(err.message || 'Could not load audit trail.')
    }
  }

  const canModify =
    !plan.is_stale &&
    (plan.review_status === 'Draft' || plan.review_status === 'Needs Revision')

  const handleSelectOption = async (idx) => {
    setBusy(true)
    try {
      await api.selectPlanOption(plan.id, idx, plan.version)
      onSuccess(`Selected Option ${idx + 1}.`)
      await onRefresh(true)
    } catch (err) {
      onError(err.message || 'Could not select option.')
    } finally {
      setBusy(false)
    }
  }

  const handleReplace = async () => {
    setBusy(true)
    setReplacing(true)
    try {
      const created = await api.replaceMeal(plan.id, {
        slot: replaceSlot,
        feedback: replaceFeedback,
        plan_index: plan.selected_plan_index || 0,
      })
      if (onPlanCreated) {
        onPlanCreated(created)
      } else {
        await onRefresh(true)
      }
    } catch (err) {
      onError(err.message || 'Could not request replacement.')
    } finally {
      setReplacing(false)
      setBusy(false)
    }
  }

  const handleSubmitForReview = async () => {
    setBusy(true)
    try {
      await api.submitPlan(plan.id)
      onSuccess('Draft meal plan submitted for trainer review.')
      await onRefresh(true)
    } catch (err) {
      onError(err.message || 'Could not submit plan.')
    } finally {
      setBusy(false)
    }
  }

  const canSubmit =
    plan.engine_status === 'CANDIDATE_GENERATED' &&
    !plan.is_stale &&
    (plan.review_status === 'Draft' || plan.review_status === 'Needs Revision')

  return (
    <article
      id={`plan-card-${plan.id}`}
      className="card info-card"
      style={
        isHighlighted
          ? {
              boxShadow: '0 0 0 2px var(--green-primary)',
              transition: 'box-shadow 0.2s ease',
            }
          : { transition: 'box-shadow 0.2s ease' }
      }
    >
      <div className="review-card__top">
        <div>
          <h3 className="info-card__title">{plan.title}</h3>
          <p className="form-hint">
            Generated {formatDateTime(plan.created_at)} · Catalogue: <code>{plan.catalogue_version || 'unknown'}</code> ·
            Allergies screened: {plan.normalized_allergies?.length ? plan.normalized_allergies.join(', ') : 'none (confirmed)'}
          </p>
        </div>
        <div className="form-actions">
          {isHighlighted && <span className="badge badge--safe">New Draft</span>}
          {replacement && <span className="badge badge--info">Swapped {replacement.slot}</span>}
          <span className={`badge ${engineBadgeClass(plan.engine_status)}`}>{plan.engine_status}</span>
          <span className={`badge ${reviewBadgeClass(plan.review_status)}`}>{plan.review_status}</span>
          {plan.is_stale && <span className="badge badge--warn">Stale</span>}
        </div>
      </div>

      {replacement && (
        <div className={`banner ${options.length > 0 ? 'banner--safe' : 'banner--warn'}`}>
          <span>
            <strong>Slot Replacement ({replacement.slot} · {replacement.feedback}):</strong>{' '}
            Removed <code>{replacement.removed}</code>
            {firstOptionMealName ? (
              <>
                {' '}→ <strong>{firstOptionMealName}</strong> (other slots kept unchanged).
              </>
            ) : (
              ' — no alternative met the current nutrition bounds and allergy rules.'
            )}
          </span>
        </div>
      )}

      {plan.is_stale && (
        <div className="banner banner--warn">
          <span><strong>Stale Plan:</strong> {plan.stale_reason || 'Profile changed; please regenerate.'}</span>
        </div>
      )}

      {result.message && (
        <div className={`banner ${plan.engine_status === 'CANDIDATE_GENERATED' ? 'banner--info' : 'banner--error'}`}>
          <span>{result.message}</span>
        </div>
      )}

      {plan.reviewer_comment && (
        <div className="banner banner--safe">
          <span>
            <strong>Trainer Note ({plan.reviewer_name || 'Assigned Trainer'}):</strong> {plan.reviewer_comment}
          </span>
        </div>
      )}

      {options.length > 0 && (
        <div className="form-stack">
          {options.map((opt, idx) => {
            const isSelected = idx === (plan.selected_plan_index || 0)
            return (
              <div
                key={idx}
                className={`plan-option-card ${isSelected ? 'plan-option-card--selected' : ''}`}
              >
                <div className="review-card__top">
                  <strong>
                    Option {idx + 1} — {opt.daily_totals.kcal} kcal · P {opt.daily_totals.protein_g}g · C{' '}
                    {opt.daily_totals.carbs_g}g · F {opt.daily_totals.fat_g}g
                  </strong>
                  <div className="form-actions">
                    <span className="badge badge--neutral">Score: {opt.score?.total ?? '—'}</span>
                    {!isSelected ? (
                      <button
                        type="button"
                        className="btn btn--secondary btn--sm"
                        disabled={busy || !canModify}
                        title={!canModify ? 'Only fresh Draft or Needs Revision plans can be modified.' : undefined}
                        onClick={() => handleSelectOption(idx)}
                      >
                        Select Option
                      </button>
                    ) : (
                      <span className="badge badge--safe">Selected</span>
                    )}
                  </div>
                </div>
                <div className="meal-slot-grid">
                  {['breakfast', 'lunch', 'dinner'].map((slot) => {
                    const mid = opt.meals?.[slot]
                    const meal = screenedMap[mid]
                    return (
                      <div key={slot} className="meal-slot-box">
                        <span className="meal-slot-box__label">{slot}</span>
                        <span className="meal-slot-box__name">{meal?.name || mid}</span>
                        {meal?.nutrients && (
                          <span className="meal-slot-box__meta">
                            {meal.nutrients.kcal} kcal · P {meal.nutrients.protein_g}g · C {meal.nutrients.carbs_g}g · F {meal.nutrients.fat_g}g
                          </span>
                        )}
                        {meal?.portions && (
                          <span className="form-hint">
                            {meal.portions.map((p) => `${p.ingredient} ${p.grams}g (${p.source_id})`).join(', ')}
                          </span>
                        )}
                      </div>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      )}

      {options.length === 0 && exclusionKeys.length > 0 && (
        <div>
          <h4 className="form-label" style={{ marginBottom: 6 }}>
            Engine Screening Exclusions ({exclusionKeys.length} meals blocked for safety)
          </h4>
          <ul className="exclusions-list">
            {exclusionKeys.map((mid) => (
              <li key={mid}>
                <strong>{mid}:</strong> {Array.isArray(exclusions[mid]) ? exclusions[mid].join(', ') : String(exclusions[mid])}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="form-actions" style={{ paddingTop: 8, borderTop: '1px solid var(--border-light)' }}>
        {canSubmit && (
          <button type="button" className="btn btn--primary" disabled={busy} onClick={handleSubmitForReview}>
            <Icon name="clipboardCheck" size={16} /> Submit for Trainer Review
          </button>
        )}

        {options.length > 0 && canModify && (
          <div className="form-actions">
            <select
              className="form-select"
              style={{ width: 'auto' }}
              value={replaceSlot}
              onChange={(e) => setReplaceSlot(e.target.value)}
            >
              <option value="breakfast">Swap Breakfast</option>
              <option value="lunch">Swap Lunch</option>
              <option value="dinner">Swap Dinner</option>
            </select>
            <select
              className="form-select"
              style={{ width: 'auto' }}
              value={replaceFeedback}
              onChange={(e) => setReplaceFeedback(e.target.value)}
            >
              <option value="disliked">Disliked</option>
              <option value="skipped">Skipped</option>
              <option value="repeat">Repeat</option>
            </select>
            <button type="button" className="btn btn--secondary btn--sm" disabled={busy} onClick={handleReplace}>
              <Icon name="refresh" size={14} /> {replacing ? 'Replacing...' : 'Replace Slot'}
            </button>
          </div>
        )}

        <button type="button" className="btn btn--ghost btn--sm" onClick={handleLoadAudit}>
          {showAudit ? 'Hide Audit History' : 'View Audit History'}
        </button>
      </div>

      {showAudit && (
        <div className="audit-timeline">
          {audit.length === 0 ? (
            <span className="form-hint">No audit entries found.</span>
          ) : (
            audit.map((a) => (
              <div key={a.id} className="audit-item">
                <span className="audit-item__head">
                  {a.action} — {a.actor_name} ({a.actor_role})
                  {a.new_status ? ` → ${a.new_status}` : ''}
                </span>
                {a.comment && <span>{a.comment}</span>}
                <span className="audit-item__meta">{formatDateTime(a.created_at)}</span>
              </div>
            ))
          )}
        </div>
      )}
    </article>
  )
}

export function RecommendationsPage({ onNavigate, onDataChange }) {
  const { profile } = useAuth()
  const [plans, setPlans] = useState([])
  const [engineInfo, setEngineInfo] = useState(null)
  const [title, setTitle] = useState('')
  const [topK, setTopK] = useState(3)
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [highlightedPlanId, setHighlightedPlanId] = useState(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const loadData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    setError('')
    try {
      const [planRows, info] = await Promise.all([api.getRecommendations(), api.getEngineInfo()])
      setPlans(planRows)
      setEngineInfo(info)
    } catch (err) {
      setError(err.message || 'Failed to load recommendations.')
    } finally {
      if (!silent) setLoading(false)
    }
  }, [])

  const handlePlanCreated = useCallback(
    (created) => {
      setError('')
      setSuccess('')
      setPlans((prev) => [created, ...prev.filter((item) => item.id !== created.id)])
      setHighlightedPlanId(created.id)
      const replacement = created.result_payload?.replacement
      if (replacement) {
        if (created.engine_status === 'CANDIDATE_GENERATED' && created.result_payload?.plans?.length > 0) {
          const opt = created.result_payload.plans[0]
          const newId = opt.meals?.[replacement.slot]
          const screened = Object.fromEntries(
            (created.result_payload.screened_meals || []).map((m) => [m.id, m]),
          )
          const newName = newId ? (screened[newId]?.name || newId) : 'updated option'
          setSuccess(
            `Created new draft "${created.title}": swapped ${replacement.slot} (removed ${replacement.removed} → ${newName}). Other slots kept unchanged.`,
          )
        } else {
          setError(
            `Could not find an eligible ${replacement.slot} replacement within current bounds/allergies (${created.engine_status}). Your original plan remains unchanged.`,
          )
        }
      }
      if (onDataChange) onDataChange()
      window.requestAnimationFrame(() => {
        window.setTimeout(() => {
          const el = document.getElementById(`plan-card-${created.id}`)
          if (el) {
            el.scrollIntoView({ behavior: 'smooth', block: 'start' })
          }
        }, 40)
      })
    },
    [onDataChange],
  )

  useEffect(() => {
    let active = true
    Promise.all([api.getRecommendations(), api.getEngineInfo()])
      .then(([planRows, info]) => {
        if (!active) return
        setPlans(planRows)
        setEngineInfo(info)
      })
      .catch((err) => {
        if (active) setError(err.message || 'Failed to load recommendations.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const hasTargets = profile?.daily_bounds && Object.keys(profile.daily_bounds).length > 0
  const allergyReady = profile?.allergies_declared || (profile?.allergies_count || 0) > 0

  const handleGenerate = async (event) => {
    event.preventDefault()
    setError('')
    setSuccess('')
    setGenerating(true)
    try {
      const created = await api.generateRecommendation({
        title: title.trim() || null,
        top_k: Number(topK),
      })
      setTitle('')
      if (created.engine_status === 'CANDIDATE_GENERATED') {
        setSuccess('AI/ML engine generated draft meal plans. Review and submit one to your trainer for approval.')
      } else {
        setSuccess(`AI/ML engine completed screening with status: ${created.engine_status}. See exclusions below.`)
      }
      await loadData()
      if (onDataChange) onDataChange()
    } catch (err) {
      setError(err.message || 'Failed to generate recommendation.')
    } finally {
      setGenerating(false)
    }
  }

  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">AI/ML Nutrition Plans</h1>
        <p className="subpage__subtitle">
          Powered directly by the teammate&apos;s AIML_Nutrition_Project engine ({engineInfo?.catalogue_version || 'USDA-SR-Legacy-2018-04'})
        </p>
      </div>

      <div className="banner banner--info">
        <div>
          <strong>Engine Scope &amp; Safety:</strong> {engineInfo?.mapped_ingredients_count || 19} mapped USDA
          ingredients · {engineInfo?.meal_templates_count || 17} fixed meal templates · Outputs are{' '}
          <strong>drafts only</strong> and always require professional trainer review. Declared
          allergies are strictly enforced by the engine and never removed automatically.
        </div>
      </div>

      {error && <div className="banner banner--error" role="alert">{error}</div>}
      {success && <div className="banner banner--safe">{success}</div>}

      <section className="card info-card">
        <h2 className="info-card__title">Generate Meal Recommendation</h2>

        <div className="detail-list" style={{ marginBottom: 6 }}>
          <div className="detail-list__row">
            <dt>Diet Preference</dt>
            <dd style={{ textTransform: 'capitalize' }}>{profile?.diet}</dd>
          </div>
          <div className="detail-list__row">
            <dt>Allergy Declaration</dt>
            <dd>
              {!allergyReady ? (
                <button type="button" className="btn btn--secondary btn--sm" onClick={() => onNavigate('allergies')}>
                  Complete Allergy Declaration
                </button>
              ) : profile?.allergies_count > 0 ? (
                <span className="badge badge--danger">{profile.allergies_count} declared (strict blocking active)</span>
              ) : (
                <span className="badge badge--safe">Confirmed: 0 allergies</span>
              )}
            </dd>
          </div>
          <div className="detail-list__row">
            <dt>Daily Nutrition Bounds</dt>
            <dd>
              {hasTargets ? (
                <>
                  {Object.entries(profile.daily_bounds)
                    .map(([k, v]) => `${k}: ${formatBound(v)}`)
                    .join(' · ')}
                  {profile.targets_version ? ` (v${profile.targets_version})` : ''}
                </>
              ) : (
                <span className="badge badge--warn">Awaiting assigned trainer bounds</span>
              )}
            </dd>
          </div>
        </div>

        <form className="form-grid form-grid--3" onSubmit={handleGenerate}>
          <div className="form-field">
            <label htmlFor="plan-title" className="form-label">Plan Title (optional)</label>
            <input
              id="plan-title"
              type="text"
              className="form-input"
              placeholder="e.g. Week 52 Draft Plan"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div className="form-field">
            <label htmlFor="plan-topk" className="form-label">Options to Return (1–10)</label>
            <input
              id="plan-topk"
              type="number"
              min="1"
              max="10"
              className="form-input"
              value={topK}
              onChange={(e) => setTopK(e.target.value)}
            />
          </div>
          <div className="form-field" style={{ justifyContent: 'flex-end' }}>
            <button
              type="submit"
              className="btn btn--primary"
              disabled={generating || !allergyReady || !hasTargets}
            >
              <Icon name="sparkles" size={16} />
              {generating ? 'Running Engine...' : 'Generate Draft Plan'}
            </button>
          </div>
        </form>
      </section>

      {loading ? (
        <div className="card loading-state">Loading meal plans...</div>
      ) : plans.length === 0 ? (
        <div className="card subpage__empty">No AI/ML recommendation runs yet. Generate your first draft above.</div>
      ) : (
        <div className="form-stack">
          {plans.map((plan) => (
            <PlanResultDetail
              key={plan.id}
              plan={plan}
              isHighlighted={plan.id === highlightedPlanId}
              onRefresh={loadData}
              onPlanCreated={handlePlanCreated}
              onError={setError}
              onSuccess={setSuccess}
            />
          ))}
        </div>
      )}
    </div>
  )
}
