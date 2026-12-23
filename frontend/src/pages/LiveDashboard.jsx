import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { Icon } from '../components/Icons'
import { SummaryCard } from '../components/SummaryCard'
import { useAuth } from '../context/AuthContext'
import { engineBadgeClass, formatBound, reviewBadgeClass, todayISO } from '../utils/formatters'
import '../components/NutritionOverview.css'
import '../components/AllergyWarnings.css'
import '../components/RecentMealPlans.css'
import './Dashboard.css'

export function LiveDashboard({ onNavigate, refreshKey }) {
  const { profile } = useAuth()
  const [summary, setSummary] = useState(null)
  const [allergies, setAllergies] = useState([])
  const [plans, setPlans] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setError('')
      try {
        const [sumRes, algRes, planRes] = await Promise.all([
          api.getNutritionSummary(todayISO()),
          api.getAllergies(),
          api.getRecommendations(),
        ])
        if (!active) return
        setSummary(sumRes)
        setAllergies(algRes)
        setPlans(planRes)
      } catch (err) {
        if (active) setError(err.message || 'Failed to load dashboard data.')
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [refreshKey])

  const firstName = (profile?.name || 'Member').split(' ')[0]
  const totals = summary?.totals || { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0, entries_count: 0 }
  const kcalTarget = summary?.targets?.kcal?.max ?? summary?.targets?.kcal?.min ?? null
  const caloriePct = kcalTarget ? Math.min(100, Math.round((totals.kcal / kcalTarget) * 100)) : 0
  const radius = 56
  const circumference = 2 * Math.PI * radius
  const strokeDashoffset = circumference - (caloriePct / 100) * circumference

  const severeCount = allergies.filter((a) => a.severity === 'Severe').length
  const pendingCount = plans.filter((p) => p.review_status === 'Pending Review').length
  const approvedCount = plans.filter((p) => p.review_status === 'Approved').length
  const weekly = summary?.weekly_history || []
  const maxWeekly = Math.max(100, kcalTarget || 0, ...weekly.map((d) => d.kcal || 0))

  if (loading) {
    return <div className="card loading-state">Loading your live dashboard...</div>
  }

  return (
    <div className="dashboard">
      <div className="dashboard__welcome">
        <div>
          <h1 className="dashboard__title">Welcome back, {firstName}</h1>
          <p className="dashboard__subtitle">
            Live overview of your daily food intake, allergy profile, AI/ML meal drafts, and trainer reviews.
          </p>
        </div>
        <div className="dashboard__actions">
          <button type="button" className="btn btn--secondary" onClick={() => onNavigate('tracker')}>
            Log Today&apos;s Food
          </button>
          <button type="button" className="btn btn--primary" onClick={() => onNavigate('plans')}>
            Generate Meal Plan
          </button>
        </div>
      </div>

      {error && <div className="banner banner--error">{error}</div>}

      <section className="dashboard__summary-grid" aria-label="Dashboard summary metrics">
        <SummaryCard
          label="Today's Calories"
          value={`${totals.kcal}`}
          trend={kcalTarget ? `Target: ${formatBound(summary?.targets?.kcal, 'kcal')}` : 'No calorie target set yet'}
          trendType="neutral"
          icon="flame"
          accent="sage"
        />
        <SummaryCard
          label="Declared Allergies"
          value={String(allergies.length)}
          trend={
            allergies.length > 0
              ? `${severeCount} severe · strict blocking active`
              : profile?.allergies_declared
                ? 'Confirmed: 0 allergies'
                : 'Declaration incomplete'
          }
          trendType={allergies.length > 0 ? 'alert' : profile?.allergies_declared ? 'positive' : 'pending'}
          icon="shieldAlert"
          accent="red"
        />
        <SummaryCard
          label="Food Entries Today"
          value={String(totals.entries_count)}
          trend={`P ${totals.protein_g}g · C ${totals.carbs_g}g · F ${totals.fat_g}g`}
          trendType="positive"
          icon="utensils"
          accent="green"
        />
        <SummaryCard
          label="Pending Reviews"
          value={String(pendingCount)}
          trend={`${approvedCount} approved · ${plans.length} total plans`}
          trendType={pendingCount > 0 ? 'pending' : 'neutral'}
          icon="clipboardCheck"
          accent="amber"
        />
      </section>

      <div className="dashboard__main-grid">
        <section className="card nutrition-panel">
          <div className="nutrition-panel__header">
            <div>
              <h2 className="nutrition-panel__title">Today&apos;s Nutrition Overview</h2>
              <p className="nutrition-panel__subtitle">
                Computed from PostgreSQL food logs using USDA FoodData Central SR Legacy
              </p>
            </div>
            <span className="badge badge--safe">{totals.verified_entries_count || 0} verified</span>
          </div>

          <div className="nutrition-panel__main">
            <div className="calorie-ring">
              <svg viewBox="0 0 140 140" className="calorie-ring__svg">
                <circle cx="70" cy="70" r={radius} className="calorie-ring__track" />
                <circle
                  cx="70"
                  cy="70"
                  r={radius}
                  className="calorie-ring__progress"
                  strokeDasharray={circumference}
                  strokeDashoffset={strokeDashoffset}
                />
              </svg>
              <div className="calorie-ring__center">
                <span className="calorie-ring__value">{totals.kcal}</span>
                <span className="calorie-ring__unit">
                  {kcalTarget ? `of ${kcalTarget} kcal` : 'kcal logged'}
                </span>
                {kcalTarget && (
                  <span className="calorie-ring__remaining">{caloriePct}%</span>
                )}
              </div>
            </div>

            <div className="macro-list">
              {[
                { label: 'Protein', key: 'protein_g', val: totals.protein_g, color: '#2e7d5b' },
                { label: 'Carbohydrates', key: 'carbs_g', val: totals.carbs_g, color: '#58a482' },
                { label: 'Fat', key: 'fat_g', val: totals.fat_g, color: '#8ac5a6' },
              ].map((m) => {
                const limit = summary?.targets?.[m.key]
                const refGoal = limit?.max ?? limit?.min ?? 0
                const pct = refGoal > 0 ? Math.min(100, Math.round((m.val / refGoal) * 100)) : 0
                return (
                  <div key={m.key} className="macro-item">
                    <div className="macro-item__labels">
                      <span className="macro-item__name">{m.label}</span>
                      <span className="macro-item__amount">
                        <strong>{m.val} g</strong>
                        {limit ? ` / ${formatBound(limit, 'g')}` : ' (no target)'}
                      </span>
                    </div>
                    <div className="progress-track">
                      <div
                        className="progress-fill"
                        style={{ width: `${pct}%`, backgroundColor: m.color }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          <div className="nutrition-panel__divider" />

          <div className="weekly-chart">
            <div className="weekly-chart__header">
              <h3 className="nutrition-subhead">7-Day Calorie Trend</h3>
              <span className="weekly-chart__goal">
                Target: {kcalTarget ? `${kcalTarget} kcal` : 'Not configured'}
              </span>
            </div>
            <div className="weekly-chart__bars">
              {weekly.map((entry, idx) => {
                const h = Math.round(((entry.kcal || 0) / maxWeekly) * 100)
                const isToday = idx === weekly.length - 1
                return (
                  <div key={entry.date} className="weekly-bar">
                    <div className="weekly-bar__track" title={`${entry.date}: ${entry.kcal} kcal`}>
                      <div
                        className={`weekly-bar__fill ${isToday ? 'weekly-bar__fill--today' : ''}`}
                        style={{ height: `${h}%` }}
                      />
                    </div>
                    <span className="weekly-bar__day">{entry.day}</span>
                  </div>
                )
              })}
            </div>
          </div>
        </section>

        <section className="card allergy-panel">
          <div className="allergy-panel__header">
            <div className="allergy-panel__title-group">
              <span className="allergy-panel__header-icon" aria-hidden="true">
                <Icon name="alertTriangle" size={18} />
              </span>
              <div>
                <h2 className="allergy-panel__title">Allergy Profile &amp; Safety</h2>
                <p className="allergy-panel__subtitle">
                  Active declarations enforced by the AI/ML engine
                </p>
              </div>
            </div>
            <button type="button" className="btn btn--ghost" onClick={() => onNavigate('allergies')}>
              Manage
              <Icon name="chevronRight" size={16} />
            </button>
          </div>

          {allergies.length === 0 ? (
            <div className="allergy-panel__empty">
              <div className="allergy-panel__empty-msg">
                <Icon name="checkCircle" size={20} />
                <span>
                  {profile?.allergies_declared
                    ? 'You confirmed zero known allergies.'
                    : 'Please complete your allergy declaration before generating meal plans.'}
                </span>
              </div>
            </div>
          ) : (
            <div className="allergy-panel__list">
              {allergies.map((a) => (
                <article
                  key={a.id}
                  className={`allergy-item ${a.severity === 'Severe' ? 'allergy-item--severe' : 'allergy-item--moderate'}`}
                >
                  <div className="allergy-item__top">
                    <div className="allergy-item__badges">
                      <span className={`badge ${a.severity === 'Severe' ? 'badge--danger' : 'badge--warn'}`}>
                        {a.severity}
                      </span>
                      <span className="badge badge--neutral">{a.allergen_key}</span>
                    </div>
                  </div>
                  <p className="allergy-item__description">
                    {a.avoid_notes || a.reaction || 'Strict allergen screening active. Draft plans are blocked until verified allergen evidence is available.'}
                  </p>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="card plans-panel">
        <div className="plans-panel__header">
          <div>
            <h2 className="plans-panel__title">Recent AI/ML Meal Plans</h2>
            <p className="plans-panel__subtitle">Latest drafts and professional review statuses</p>
          </div>
          <button type="button" className="btn btn--ghost" onClick={() => onNavigate('plans')}>
            Open Plans <Icon name="chevronRight" size={16} />
          </button>
        </div>

        {plans.length === 0 ? (
          <div className="plans-panel__empty">
            No meal plans generated yet. Set your allergy declaration and daily targets, then click &quot;Generate Meal Plan&quot;.
          </div>
        ) : (
          <div className="plans-table-wrap">
            <table className="plans-table">
              <thead>
                <tr>
                  <th>Plan</th>
                  <th>Engine Status</th>
                  <th>Review Status</th>
                  <th>Reviewer</th>
                </tr>
              </thead>
              <tbody>
                {plans.slice(0, 5).map((p) => (
                  <tr key={p.id}>
                    <td>
                      <div className="plan-cell">
                        <span className="plan-cell__name">{p.title}</span>
                        <span className="plan-cell__meta">
                          {p.catalogue_version} {p.is_stale ? '· Stale' : ''}
                        </span>
                      </div>
                    </td>
                    <td>
                      <span className={`badge ${engineBadgeClass(p.engine_status)}`}>{p.engine_status}</span>
                    </td>
                    <td>
                      <span className={`badge ${reviewBadgeClass(p.review_status)}`}>{p.review_status}</span>
                    </td>
                    <td>{p.reviewer_name || 'Awaiting assignment/review'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
