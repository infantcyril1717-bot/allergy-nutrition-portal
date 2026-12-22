import { Icon } from './Icons'
import './AllergyWarnings.css'

export function AllergyWarnings({ warnings, onDismiss, onRestore, onViewAllergies }) {
  return (
    <section
      id="allergy-warnings-section"
      className="card allergy-panel"
      aria-labelledby="allergy-warnings-heading"
    >
      <div className="allergy-panel__header">
        <div className="allergy-panel__title-group">
          <span className="allergy-panel__header-icon" aria-hidden="true">
            <Icon name="alertTriangle" size={18} />
          </span>
          <div>
            <h2 id="allergy-warnings-heading" className="allergy-panel__title">
              Allergy Warnings
            </h2>
            <p className="allergy-panel__subtitle">
              Active ingredient and cross-contamination alerts based on your allergy profile
            </p>
          </div>
        </div>

        <button type="button" className="btn btn--ghost" onClick={onViewAllergies}>
          Manage Allergies
          <Icon name="chevronRight" size={16} />
        </button>
      </div>

      {warnings.length === 0 ? (
        <div className="allergy-panel__empty">
          <div className="allergy-panel__empty-msg">
            <Icon name="checkCircle" size={20} />
            <span>No active allergy warnings. All reviewed items appear clear.</span>
          </div>
          {onRestore && (
            <button type="button" className="btn btn--secondary allergy-item__btn" onClick={onRestore}>
              Restore Sample Alerts
            </button>
          )}
        </div>
      ) : (
        <div className="allergy-panel__list">
          {warnings.map((warning) => {
            const isSevere = warning.severity === 'Severe'
            return (
              <article
                key={warning.id}
                className={`allergy-item ${isSevere ? 'allergy-item--severe' : 'allergy-item--moderate'}`}
              >
                <div className="allergy-item__top">
                  <div className="allergy-item__badges">
                    <span className={`badge ${isSevere ? 'badge--danger' : 'badge--warn'}`}>
                      {warning.severity}
                    </span>
                    <span className="badge badge--neutral">{warning.allergen}</span>
                  </div>
                  <span className="allergy-item__time">{warning.updatedAt}</span>
                </div>

                <h3 className="allergy-item__title">{warning.title}</h3>
                <p className="allergy-item__description">{warning.description}</p>

                <div className="allergy-item__footer">
                  <span className="allergy-item__plan">Plan: {warning.relatedPlan}</span>
                  <div className="allergy-item__actions">
                    <button
                      type="button"
                      className="btn btn--secondary allergy-item__btn"
                      onClick={() => onDismiss(warning.id)}
                    >
                      Mark Reviewed
                    </button>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}
