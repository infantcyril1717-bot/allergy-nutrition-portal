import { Icon } from './Icons'
import './SummaryCard.css'

export function SummaryCard({ label, value, trend, trendType, icon, accent }) {
  return (
    <article className="card summary-card">
      <div className="summary-card__top">
        <span className="summary-card__label">{label}</span>
        <span className={`summary-card__icon summary-card__icon--${accent}`} aria-hidden="true">
          <Icon name={icon} size={18} />
        </span>
      </div>
      <div className="summary-card__value">{value}</div>
      <p className={`summary-card__trend summary-card__trend--${trendType}`}>{trend}</p>
    </article>
  )
}
