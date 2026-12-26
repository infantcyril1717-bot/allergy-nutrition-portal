import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { Icon } from '../components/Icons'
import { SummaryCard } from '../components/SummaryCard'
import {
  engineBadgeClass,
  formatBound,
  formatDateTime,
  reviewBadgeClass,
  todayISO,
} from '../utils/formatters'

function TrainerPlanReviewCard({ plan, onReviewed, onError }) {
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const [audit, setAudit] = useState([])
  const [showAudit, setShowAudit] = useState(false)

  const result = plan.result_payload || {}
  const options = result.plans || []
  const screenedMap = Object.fromEntries((result.screened_meals || []).map((m) => [m.id, m]))
  const selectedOpt = options[plan.selected_plan_index || 0]
  const isPending = plan.review_status === 'Pending Review'
  const canApprove =
    isPending &&
    plan.engine_status === 'CANDIDATE_GENERATED' &&
    !plan.is_stale &&
    (!plan.normalized_allergies || plan.normalized_allergies.length === 0)
  const canReject = isPending
  const canRequestRevision = isPending || plan.review_status === 'Approved'

  const handleAction = async (action) => {
    if (comment.trim().length < 2) {
      onError('Please enter a review comment before submitting your decision.')
      return
    }
    setBusy(true)
    try {
      await api.reviewPlan(plan.id, action, comment.trim(), plan.version)
      setComment('')
      await onReviewed(`Plan "${plan.title}" marked as ${action === 'approve' ? 'Approved' : action === 'reject' ? 'Rejected' : 'Needs Revision'}.`)
    } catch (err) {
      onError(err.message || 'Review action failed.')
    } finally {
      setBusy(false)
    }
  }

  const toggleAudit = async () => {
    if (showAudit) {
      setShowAudit(false)
      return
    }
    try {
      const rows = await api.getTrainerPlanAudit(plan.id)
      setAudit(rows)
      setShowAudit(true)
    } catch (err) {
      onError(err.message || 'Could not load audit trail.')
    }
  }

  return (
    <article className="card info-card">
      <div className="review-card__top">
        <div>
          <h3 className="info-card__title">{plan.title}</h3>
          <p className="form-hint">
            Client: <strong>{plan.client_name || `#${plan.client_id}`}</strong> · Generated {formatDateTime(plan.created_at)} ·
            Allergies: {plan.normalized_allergies?.length ? plan.normalized_allergies.join(', ') : 'none (confirmed)'}
          </p>
        </div>
        <div className="form-actions">
          <span className={`badge ${engineBadgeClass(plan.engine_status)}`}>{plan.engine_status}</span>
          <span className={`badge ${reviewBadgeClass(plan.review_status)}`}>{plan.review_status}</span>
          {plan.is_stale && <span className="badge badge--warn">Stale</span>}
        </div>
      </div>

      {selectedOpt ? (
        <div className="plan-option-card plan-option-card--selected">
          <strong>
            Selected Option {(plan.selected_plan_index || 0) + 1}: {selectedOpt.daily_totals.kcal} kcal · P{' '}
            {selectedOpt.daily_totals.protein_g}g · C {selectedOpt.daily_totals.carbs_g}g · F {selectedOpt.daily_totals.fat_g}g
          </strong>
          <div className="meal-slot-grid">
            {['breakfast', 'lunch', 'dinner'].map((slot) => {
              const mid = selectedOpt.meals?.[slot]
              const meal = screenedMap[mid]
              return (
                <div key={slot} className="meal-slot-box">
                  <span className="meal-slot-box__label">{slot}</span>
                  <span className="meal-slot-box__name">{meal?.name || mid}</span>
                  {meal?.nutrients && (
                    <span className="meal-slot-box__meta">
                      {meal.nutrients.kcal} kcal · P {meal.nutrients.protein_g}g
                    </span>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      ) : (
        <div className="banner banner--error">
          <span>{result.message || 'No eligible candidate plan was generated.'}</span>
        </div>
      )}

      {plan.reviewer_comment && (
        <p className="form-hint">
          <strong>Last review comment ({formatDateTime(plan.reviewed_at)}):</strong> {plan.reviewer_comment}
        </p>
      )}

      <div className="form-stack">
        <div className="form-field">
          <label className="form-label" htmlFor={`review-comment-${plan.id}`}>Professional Review Comment</label>
          <textarea
            id={`review-comment-${plan.id}`}
            className="form-textarea"
            placeholder="Document allergen checks, portion notes, or requested modifications..."
            value={comment}
            onChange={(e) => setComment(e.target.value)}
          />
        </div>
        <div className="form-actions">
          <button
            type="button"
            className="btn btn--primary"
            disabled={busy || !canApprove}
            title={!canApprove ? 'Only fresh, unblocked Pending Review plans without declared allergies can be approved.' : undefined}
            onClick={() => handleAction('approve')}
          >
            <Icon name="checkCircle" size={16} /> Approve
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            disabled={busy || !canRequestRevision}
            title={!canRequestRevision ? 'Revision can only be requested for Pending Review or Approved plans.' : undefined}
            onClick={() => handleAction('request_revision')}
          >
            Request Modification
          </button>
          <button
            type="button"
            className="btn btn--danger"
            disabled={busy || !canReject}
            title={!canReject ? 'Only Pending Review plans can be rejected.' : undefined}
            onClick={() => handleAction('reject')}
          >
            <Icon name="xCircle" size={16} /> Reject
          </button>
          <button type="button" className="btn btn--ghost btn--sm" onClick={toggleAudit}>
            {showAudit ? 'Hide Audit History' : 'Audit History'}
          </button>
        </div>
      </div>

      {showAudit && (
        <div className="audit-timeline">
          {audit.map((a) => (
            <div key={a.id} className="audit-item">
              <span className="audit-item__head">
                {a.action} — {a.actor_name} ({a.actor_role}) {a.new_status ? `→ ${a.new_status}` : ''}
              </span>
              {a.comment && <span>{a.comment}</span>}
              <span className="audit-item__meta">{formatDateTime(a.created_at)}</span>
            </div>
          ))}
        </div>
      )}
    </article>
  )
}

export function TrainerDashboard({ onNavigate, onSelectClient }) {
  const [clients, setClients] = useState([])
  const [reviews, setReviews] = useState([])
  const [assignEmail, setAssignEmail] = useState('')
  const [assignNotes, setAssignNotes] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [cList, rList] = await Promise.all([api.getTrainerClients(), api.getTrainerReviews()])
      setClients(cList)
      setReviews(rList)
    } catch (err) {
      setError(err.message || 'Failed to load trainer dashboard.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([api.getTrainerClients(), api.getTrainerReviews()])
      .then(([cList, rList]) => {
        if (!active) return
        setClients(cList)
        setReviews(rList)
      })
      .catch((err) => {
        if (active) setError(err.message || 'Failed to load trainer dashboard.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const handleAssign = async (event) => {
    event.preventDefault()
    setError('')
    setSuccess('')
    if (!assignEmail.trim()) return
    setBusy(true)
    try {
      const res = await api.assignClient(assignEmail.trim(), assignNotes.trim())
      setAssignEmail('')
      setAssignNotes('')
      setSuccess(`Assigned client ${res.client_name} (${res.client_email}) to your care list.`)
      await loadData()
    } catch (err) {
      setError(err.message || 'Could not assign client.')
    } finally {
      setBusy(false)
    }
  }

  const pendingCount = reviews.filter((r) => r.review_status === 'Pending Review').length
  const approvedCount = reviews.filter((r) => r.review_status === 'Approved').length
  const allergyClients = clients.filter((c) => c.allergies?.length > 0).length

  if (loading) return <div className="card loading-state">Loading trainer workspace...</div>

  return (
    <div className="dashboard">
      <div className="dashboard__welcome">
        <div>
          <h1 className="dashboard__title">Trainer Review Dashboard</h1>
          <p className="dashboard__subtitle">
            Monitor assigned clients, configure professional nutrition bounds, and review AI/ML meal plans.
          </p>
        </div>
        <div className="dashboard__actions">
          <button type="button" className="btn btn--secondary" onClick={() => onNavigate('trainer-clients')}>
            View Clients
          </button>
          <button type="button" className="btn btn--primary" onClick={() => onNavigate('trainer-reviews')}>
            Open Review Queue ({pendingCount})
          </button>
        </div>
      </div>

      {error && <div className="banner banner--error" role="alert">{error}</div>}
      {success && <div className="banner banner--safe">{success}</div>}

      <section className="dashboard__summary-grid">
        <SummaryCard label="Assigned Clients" value={String(clients.length)} trend="Strict role isolation active" trendType="positive" icon="users" accent="green" />
        <SummaryCard label="Pending Reviews" value={String(pendingCount)} trend="Awaiting trainer decision" trendType={pendingCount > 0 ? 'pending' : 'neutral'} icon="clipboardCheck" accent="amber" />
        <SummaryCard label="Clients With Allergies" value={String(allergyClients)} trend="Strict engine blocking applies" trendType={allergyClients > 0 ? 'alert' : 'neutral'} icon="shieldAlert" accent="red" />
        <SummaryCard label="Approved Plans" value={String(approvedCount)} trend={`${reviews.length} total plans tracked`} trendType="positive" icon="checkCircle" accent="sage" />
      </section>

      <section className="card info-card">
        <h2 className="info-card__title">Assign Client by Email</h2>
        <p className="form-hint">You can only claim clients who are not currently assigned to another trainer.</p>
        <form className="form-grid form-grid--3" onSubmit={handleAssign}>
          <div className="form-field">
            <label htmlFor="assign-email" className="form-label">Client Email</label>
            <input id="assign-email" type="email" className="form-input" placeholder="client@example.com" value={assignEmail} onChange={(e) => setAssignEmail(e.target.value)} required />
          </div>
          <div className="form-field">
            <label htmlFor="assign-notes" className="form-label">Assignment Notes (optional)</label>
            <input id="assign-notes" type="text" className="form-input" placeholder="e.g. Initial consult" value={assignNotes} onChange={(e) => setAssignNotes(e.target.value)} />
          </div>
          <div className="form-field" style={{ justifyContent: 'flex-end' }}>
            <button type="submit" className="btn btn--primary" disabled={busy}>
              <Icon name="plus" size={16} /> {busy ? 'Assigning...' : 'Assign Client'}
            </button>
          </div>
        </form>
      </section>

      <section className="card info-card">
        <h2 className="info-card__title">Assigned Clients</h2>
        {clients.length === 0 ? (
          <p className="form-hint">No clients assigned yet. Use the form above to assign a registered client.</p>
        ) : (
          <div className="form-stack">
            {clients.map((c) => (
              <div key={c.id} className="card client-row-card">
                <div>
                  <strong>{c.name}</strong> <span className="form-hint">({c.email})</span>
                  <div className="client-row-card__meta">
                    Diet: {c.diet} · Today: {c.today_calories} kcal ({c.today_entries_count} entries) · Allergies:{' '}
                    {c.allergies.length > 0 ? c.allergies.join(', ') : c.allergies_declared ? 'Confirmed none' : 'Not declared'}
                  </div>
                </div>
                <div className="form-actions">
                  {c.pending_reviews_count > 0 && (
                    <span className="badge badge--warn">{c.pending_reviews_count} pending</span>
                  )}
                  <button type="button" className="btn btn--secondary btn--sm" onClick={() => onSelectClient(c.id)}>
                    Inspect &amp; Review
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

export function TrainerClientsPage({ selectedClientId, onSelectClient }) {
  const [clients, setClients] = useState([])
  const [detail, setDetail] = useState(null)
  const [viewDate, setViewDate] = useState(todayISO())
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [targets, setTargets] = useState({
    kcal_min: '',
    kcal_max: '',
    protein_min: '',
    protein_max: '',
    carbs_min: '',
    carbs_max: '',
    fat_min: '',
    fat_max: '',
    note: '',
  })

  const loadDetail = useCallback(async (cid, dateStr) => {
    if (!cid) {
      setDetail(null)
      return
    }
    setLoading(true)
    setError('')
    try {
      const d = await api.getTrainerClientDetail(cid, dateStr)
      setDetail(d)
      const b = d.profile?.daily_bounds || {}
      setTargets({
        kcal_min: b.kcal?.min ?? '',
        kcal_max: b.kcal?.max ?? '',
        protein_min: b.protein_g?.min ?? '',
        protein_max: b.protein_g?.max ?? '',
        carbs_min: b.carbs_g?.min ?? '',
        carbs_max: b.carbs_g?.max ?? '',
        fat_min: b.fat_g?.min ?? '',
        fat_max: b.fat_g?.max ?? '',
        note: '',
      })
    } catch (err) {
      setError(err.message || 'Failed to load client details.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    api
      .getTrainerClients()
      .then((list) => {
        if (active) setClients(list)
      })
      .catch((err) => {
        if (active) setError(err.message || 'Failed to load clients.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (!selectedClientId) return
    let active = true
    api
      .getTrainerClientDetail(selectedClientId, viewDate)
      .then((d) => {
        if (!active) return
        setDetail(d)
        const b = d.profile?.daily_bounds || {}
        setTargets({
          kcal_min: b.kcal?.min ?? '',
          kcal_max: b.kcal?.max ?? '',
          protein_min: b.protein_g?.min ?? '',
          protein_max: b.protein_g?.max ?? '',
          carbs_min: b.carbs_g?.min ?? '',
          carbs_max: b.carbs_g?.max ?? '',
          fat_min: b.fat_g?.min ?? '',
          fat_max: b.fat_g?.max ?? '',
          note: '',
        })
      })
      .catch((err) => {
        if (active) setError(err.message || 'Failed to load client details.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [selectedClientId, viewDate])

  const handleSaveTargets = async (event) => {
    event.preventDefault()
    setError('')
    setSuccess('')
    const payload = { note: targets.note.trim() || null }
    const clearNutrients = []
    const existing = detail?.profile?.daily_bounds || {}
    const mapping = [
      ['kcal', 'kcal_min', 'kcal_max'],
      ['protein_g', 'protein_min', 'protein_max'],
      ['carbs_g', 'carbs_min', 'carbs_max'],
      ['fat_g', 'fat_min', 'fat_max'],
    ]
    for (const [key, minKey, maxKey] of mapping) {
      const minStr = String(targets[minKey] ?? '').trim()
      const maxStr = String(targets[maxKey] ?? '').trim()
      if (minStr === '' && maxStr === '') {
        if (existing[key]) clearNutrients.push(key)
      } else {
        const obj = {}
        if (minStr !== '') obj.min = Number(minStr)
        if (maxStr !== '') obj.max = Number(maxStr)
        payload[key] = obj
      }
    }
    if (clearNutrients.length > 0) {
      payload.clear_nutrients = clearNutrients
    }
    try {
      const res = await api.setTrainerClientTargets(selectedClientId, payload)
      setSuccess(
        `Saved professional bounds v${res.version_entry?.version ?? ''}. ${res.stale_plans_flagged} existing plan(s) flagged stale.`,
      )
      await loadDetail(selectedClientId, viewDate)
    } catch (err) {
      setError(err.message || 'Failed to save client bounds.')
    }
  }

  return (
    <div className="subpage">
      <div className="subpage__header subpage__header--row">
        <div>
          <h1 className="subpage__title">
            {selectedClientId && detail ? `Client: ${detail.profile.name}` : 'Assigned Clients'}
          </h1>
          <p className="subpage__subtitle">
            {selectedClientId
              ? 'Allergies, daily food log, nutrition summary, professional bounds, and meal plan review'
              : 'Select an assigned client to inspect their records'}
          </p>
        </div>
        {selectedClientId && (
          <div className="form-actions">
            <input type="date" className="form-input" value={viewDate} onChange={(e) => setViewDate(e.target.value)} />
            <button type="button" className="btn btn--secondary" onClick={() => onSelectClient(null)}>
              Back to List
            </button>
          </div>
        )}
      </div>

      {error && <div className="banner banner--error" role="alert">{error}</div>}
      {success && <div className="banner banner--safe">{success}</div>}

      {!selectedClientId ? (
        loading ? <div className="card loading-state">Loading clients...</div> : clients.length === 0 ? (
          <div className="card subpage__empty">No assigned clients yet. Assign a client from the Trainer Dashboard.</div>
        ) : (
          <div className="form-stack">
            {clients.map((c) => (
              <div key={c.id} className="card client-row-card">
                <div>
                  <strong>{c.name}</strong> <span className="form-hint">({c.email})</span>
                  <div className="client-row-card__meta">
                    Diet: {c.diet} · Today: {c.today_calories} kcal · Allergies: {c.allergies.length > 0 ? c.allergies.join(', ') : c.allergies_declared ? 'Confirmed none' : 'Not declared'}
                  </div>
                </div>
                <button type="button" className="btn btn--primary btn--sm" onClick={() => onSelectClient(c.id)}>
                  Open Client Record
                </button>
              </div>
            ))}
          </div>
        )
      ) : loading || !detail ? (
        <div className="card loading-state">Loading client record...</div>
      ) : (
        <div className="form-stack">
          <div className="subpage__grid-2">
            <section className="card info-card">
              <h2 className="info-card__title">Allergies ({detail.allergies.length})</h2>
              {detail.allergies.length === 0 ? (
                <p className="form-hint">
                  {detail.profile.allergies_declared ? 'Client confirmed zero known allergies.' : 'Client has not completed allergy declaration yet.'}
                </p>
              ) : (
                <ul className="exclusions-list">
                  {detail.allergies.map((a) => (
                    <li key={a.id}>
                      <strong>{a.allergen_key}</strong> ({a.severity}) {a.reaction ? `— ${a.reaction}` : ''}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="card info-card">
              <h2 className="info-card__title">Nutrition Summary ({viewDate})</h2>
              <dl className="detail-list">
                <div className="detail-list__row"><dt>Calories</dt><dd>{detail.nutrition_summary.totals.kcal} kcal ({formatBound(detail.profile.daily_bounds?.kcal, 'kcal')})</dd></div>
                <div className="detail-list__row"><dt>Protein</dt><dd>{detail.nutrition_summary.totals.protein_g} g</dd></div>
                <div className="detail-list__row"><dt>Carbohydrates</dt><dd>{detail.nutrition_summary.totals.carbs_g} g</dd></div>
                <div className="detail-list__row"><dt>Fat</dt><dd>{detail.nutrition_summary.totals.fat_g} g</dd></div>
              </dl>
            </section>
          </div>

          <section className="card info-card">
            <div className="review-card__top">
              <h2 className="info-card__title">Set Professional Nutrition Bounds</h2>
              {detail.profile?.targets_version && (
                <span className="badge badge--safe">Current: v{detail.profile.targets_version}</span>
              )}
            </div>
            <p className="form-hint">
              Every update appends a new immutable version and flags previous plans as stale so they
              cannot remain approved under outdated limits.
            </p>
            <form className="form-stack" onSubmit={handleSaveTargets}>
              <div className="form-grid form-grid--4">
                <div className="form-field"><label className="form-label">Kcal Min</label><input type="number" step="0.1" className="form-input" value={targets.kcal_min} onChange={(e) => setTargets((t) => ({ ...t, kcal_min: e.target.value }))} /></div>
                <div className="form-field"><label className="form-label">Kcal Max</label><input type="number" step="0.1" className="form-input" value={targets.kcal_max} onChange={(e) => setTargets((t) => ({ ...t, kcal_max: e.target.value }))} /></div>
                <div className="form-field"><label className="form-label">Protein Min (g)</label><input type="number" step="0.1" className="form-input" value={targets.protein_min} onChange={(e) => setTargets((t) => ({ ...t, protein_min: e.target.value }))} /></div>
                <div className="form-field"><label className="form-label">Protein Max (g)</label><input type="number" step="0.1" className="form-input" value={targets.protein_max} onChange={(e) => setTargets((t) => ({ ...t, protein_max: e.target.value }))} /></div>
                <div className="form-field"><label className="form-label">Carbs Min (g)</label><input type="number" step="0.1" className="form-input" value={targets.carbs_min} onChange={(e) => setTargets((t) => ({ ...t, carbs_min: e.target.value }))} /></div>
                <div className="form-field"><label className="form-label">Carbs Max (g)</label><input type="number" step="0.1" className="form-input" value={targets.carbs_max} onChange={(e) => setTargets((t) => ({ ...t, carbs_max: e.target.value }))} /></div>
                <div className="form-field"><label className="form-label">Fat Min (g)</label><input type="number" step="0.1" className="form-input" value={targets.fat_min} onChange={(e) => setTargets((t) => ({ ...t, fat_min: e.target.value }))} /></div>
                <div className="form-field"><label className="form-label">Fat Max (g)</label><input type="number" step="0.1" className="form-input" value={targets.fat_max} onChange={(e) => setTargets((t) => ({ ...t, fat_max: e.target.value }))} /></div>
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="bound-change-note">Update Note (optional)</label>
                <input
                  id="bound-change-note"
                  type="text"
                  className="form-input"
                  placeholder="Reason for setting or updating professional bounds..."
                  value={targets.note}
                  onChange={(e) => setTargets((t) => ({ ...t, note: e.target.value }))}
                />
              </div>
              <div>
                <button type="submit" className="btn btn--primary">Save Professional Bounds</button>
              </div>
            </form>

            {detail.bound_history?.length > 0 && (
              <div style={{ marginTop: 10 }}>
                <h3 className="form-label" style={{ marginBottom: 8 }}>
                  Bound Version History ({detail.bound_history.length})
                </h3>
                <div className="audit-timeline">
                  {detail.bound_history.map((entry) => (
                    <div key={entry.id} className="audit-item">
                      <span className="audit-item__head">
                        v{entry.version} — {entry.updated_by_name}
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

          <section className="card info-card">
            <h2 className="info-card__title">Client Food Logs ({viewDate})</h2>
            {detail.food_logs.length === 0 ? (
              <p className="form-hint">No food logged on {viewDate}.</p>
            ) : (
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr><th>Meal</th><th>Food</th><th>Amount</th><th>Calories</th><th>P / C / F</th><th>Source</th></tr>
                  </thead>
                  <tbody>
                    {detail.food_logs.map((f) => (
                      <tr key={f.id}>
                        <td style={{ textTransform: 'capitalize' }}>{f.meal_type}</td>
                        <td>{f.food_name}</td>
                        <td>{f.quantity} {f.unit}</td>
                        <td>{f.nutrition_verified || f.nutrition_source === 'manual_label' ? `${f.kcal} kcal` : '—'}</td>
                        <td>{f.nutrition_verified || f.nutrition_source === 'manual_label' ? `${f.protein_g}g / ${f.carbs_g}g / ${f.fat_g}g` : 'Not estimated'}</td>
                        <td>
                          <span
                            className={`badge ${
                              f.nutrition_source === 'usda_sr_legacy_2018_04'
                                ? 'badge--safe'
                                : f.nutrition_source === 'manual_label'
                                  ? 'badge--info'
                                  : 'badge--warn'
                            }`}
                          >
                            {f.nutrition_source === 'usda_sr_legacy_2018_04'
                              ? 'USDA Verified'
                              : f.nutrition_source === 'manual_label'
                                ? 'Label (Unverified)'
                                : 'Unverified'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <h2 className="info-card__title">Client Meal Plans ({detail.meal_plans.length})</h2>
          {detail.meal_plans.length === 0 ? (
            <div className="card subpage__empty">No meal plans generated yet by this client.</div>
          ) : (
            detail.meal_plans.map((p) => (
              <TrainerPlanReviewCard
                key={p.id}
                plan={p}
                onError={setError}
                onReviewed={async (msg) => {
                  setSuccess(msg)
                  await loadDetail(selectedClientId, viewDate)
                }}
              />
            ))
          )}
        </div>
      )}
    </div>
  )
}

export function TrainerReviewsPage() {
  const [statusFilter, setStatusFilter] = useState('All')
  const [plans, setPlans] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const loadReviews = useCallback(async (status) => {
    setLoading(true)
    setError('')
    try {
      const rows = await api.getTrainerReviews(status)
      setPlans(rows)
    } catch (err) {
      setError(err.message || 'Failed to load review queue.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    api
      .getTrainerReviews(statusFilter)
      .then((rows) => {
        if (active) setPlans(rows)
      })
      .catch((err) => {
        if (active) setError(err.message || 'Failed to load review queue.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [statusFilter])

  return (
    <div className="subpage">
      <div className="subpage__header subpage__header--row">
        <div>
          <h1 className="subpage__title">Review Queue</h1>
          <p className="subpage__subtitle">Approve, request modifications, or reject assigned clients&apos; AI/ML drafts</p>
        </div>
        <div className="plans-panel__filters">
          {['All', 'Pending Review', 'Approved', 'Needs Revision', 'Rejected', 'Draft'].map((st) => (
            <button
              key={st}
              type="button"
              className={`filter-pill ${statusFilter === st ? 'filter-pill--active' : ''}`}
              onClick={() => setStatusFilter(st)}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="banner banner--error" role="alert">{error}</div>}
      {success && <div className="banner banner--safe">{success}</div>}

      {loading ? (
        <div className="card loading-state">Loading review queue...</div>
      ) : plans.length === 0 ? (
        <div className="card subpage__empty">No meal plans match this status filter.</div>
      ) : (
        <div className="form-stack">
          {plans.map((p) => (
            <TrainerPlanReviewCard
              key={p.id}
              plan={p}
              onError={setError}
              onReviewed={async (msg) => {
                setSuccess(msg)
                await loadReviews(statusFilter)
              }}
            />
          ))}
        </div>
      )}
    </div>
  )
}
