import { useEffect, useState } from 'react'
import { Icon } from './Icons'
import './RecentMealPlans.css'

const STATUS_FILTERS = ['All', 'Approved', 'Pending Review', 'Needs Revision']

function getReviewBadgeClass(status) {
  if (status === 'Approved') return 'badge--safe'
  if (status === 'Needs Revision') return 'badge--danger'
  return 'badge--warn'
}

function getAllergenBadgeClass(type) {
  if (type === 'safe') return 'badge--safe'
  if (type === 'danger') return 'badge--danger'
  return 'badge--warn'
}

export function RecentMealPlans({ plans, searchQuery = '', compact = false }) {
  const [statusFilter, setStatusFilter] = useState('All')
  const [selectedPlan, setSelectedPlan] = useState(null)

  useEffect(() => {
    if (!selectedPlan) return

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setSelectedPlan(null)
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [selectedPlan])

  const normalizedQuery = searchQuery.trim().toLowerCase()

  const filteredPlans = plans.filter((plan) => {
    const matchesStatus = statusFilter === 'All' || plan.reviewStatus === statusFilter
    const matchesMeals = plan.sampleMeals.some(
      (entry) =>
        entry.item.toLowerCase().includes(normalizedQuery) ||
        entry.meal.toLowerCase().includes(normalizedQuery),
    )
    const matchesQuery =
      !normalizedQuery ||
      plan.name.toLowerCase().includes(normalizedQuery) ||
      plan.reviewer.toLowerCase().includes(normalizedQuery) ||
      plan.allergenStatus.toLowerCase().includes(normalizedQuery) ||
      plan.reviewStatus.toLowerCase().includes(normalizedQuery) ||
      plan.period.toLowerCase().includes(normalizedQuery) ||
      matchesMeals
    return matchesStatus && matchesQuery
  })

  return (
    <section className="card plans-panel" aria-labelledby="recent-plans-heading">
      <div className="plans-panel__header">
        <div>
          <h2 id="recent-plans-heading" className="plans-panel__title">
            {compact ? 'Recent Meal Plans' : 'Nutrition Meal Plans'}
          </h2>
          <p className="plans-panel__subtitle">
            Allergen check status and registered dietitian review progress
          </p>
        </div>

        <div className="plans-panel__filters" role="group" aria-label="Filter plans by review status">
          {STATUS_FILTERS.map((status) => (
            <button
              key={status}
              type="button"
              className={`filter-pill ${statusFilter === status ? 'filter-pill--active' : ''}`}
              onClick={() => setStatusFilter(status)}
              aria-pressed={statusFilter === status}
            >
              {status}
            </button>
          ))}
        </div>
      </div>

      {filteredPlans.length === 0 ? (
        <div className="plans-panel__empty">
          No meal plans match the current search or status filter.
        </div>
      ) : (
        <div className="plans-table-wrap">
          <table className="plans-table">
            <thead>
              <tr>
                <th>Meal Plan</th>
                <th>Avg. Daily</th>
                <th>Allergen Check</th>
                <th>Reviewer</th>
                <th>Review Status</th>
                <th className="plans-table__action-col">Details</th>
              </tr>
            </thead>
            <tbody>
              {filteredPlans.map((plan) => (
                <tr key={plan.id}>
                  <td data-label="Meal Plan">
                    <div className="plan-cell">
                      <span className="plan-cell__name">{plan.name}</span>
                      <span className="plan-cell__meta">
                        {plan.period} · {plan.mealsCount} meals
                      </span>
                    </div>
                  </td>
                  <td data-label="Avg. Daily">
                    <span className="plan-cell__calories">{plan.avgCalories.toLocaleString()} kcal</span>
                  </td>
                  <td data-label="Allergen Check">
                    <span className={`badge ${getAllergenBadgeClass(plan.allergenType)}`}>
                      {plan.allergenStatus}
                    </span>
                  </td>
                  <td data-label="Reviewer">
                    <div className="plan-cell">
                      <span className="plan-cell__reviewer">{plan.reviewer}</span>
                      <span className="plan-cell__meta">Updated {plan.updated}</span>
                    </div>
                  </td>
                  <td data-label="Review Status">
                    <span className={`badge ${getReviewBadgeClass(plan.reviewStatus)}`}>
                      {plan.reviewStatus}
                    </span>
                  </td>
                  <td data-label="Details" className="plans-table__action-col">
                    <button
                      type="button"
                      className="btn btn--secondary plan-view-btn"
                      onClick={() => setSelectedPlan(plan)}
                    >
                      <Icon name="eye" size={15} />
                      View
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selectedPlan && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="plan-modal-title"
          onClick={() => setSelectedPlan(null)}
        >
          <div className="modal-card" onClick={(event) => event.stopPropagation()}>
            <div className="modal-card__header">
              <div>
                <h3 id="plan-modal-title" className="modal-card__title">
                  {selectedPlan.name}
                </h3>
                <p className="modal-card__meta">
                  {selectedPlan.period} · {selectedPlan.avgCalories.toLocaleString()} kcal avg/day
                </p>
              </div>
              <button
                type="button"
                className="modal-card__close"
                onClick={() => setSelectedPlan(null)}
                aria-label="Close plan details"
              >
                <Icon name="close" size={18} />
              </button>
            </div>

            <div className="modal-card__badges">
              <span className={`badge ${getReviewBadgeClass(selectedPlan.reviewStatus)}`}>
                {selectedPlan.reviewStatus}
              </span>
              <span className={`badge ${getAllergenBadgeClass(selectedPlan.allergenType)}`}>
                {selectedPlan.allergenStatus}
              </span>
            </div>

            <div className="modal-section">
              <h4 className="modal-section__title">Dietitian Review Note ({selectedPlan.reviewer})</h4>
              <p className="modal-section__note">{selectedPlan.reviewerNote}</p>
            </div>

            <div className="modal-section">
              <h4 className="modal-section__title">Sample Meals Included</h4>
              <ul className="modal-meals">
                {selectedPlan.sampleMeals.map((entry) => (
                  <li key={entry.meal} className="modal-meals__item">
                    <span className="modal-meals__type">{entry.meal}</span>
                    <span className="modal-meals__text">{entry.item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="modal-card__footer">
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => setSelectedPlan(null)}
              >
                Close Preview
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
