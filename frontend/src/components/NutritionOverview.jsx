import { Icon } from './Icons'
import './NutritionOverview.css'

export function NutritionOverview({ data }) {
  const { caloriesConsumed, caloriesGoal, hydrationLiters, hydrationGoal, macros, micronutrients, weeklyIntake } = data
  const caloriePct = Math.min(100, Math.round((caloriesConsumed / caloriesGoal) * 100))
  const remaining = Math.max(0, caloriesGoal - caloriesConsumed)
  const hydrationPct = Math.min(100, Math.round((hydrationLiters / hydrationGoal) * 100))

  const radius = 56
  const circumference = 2 * Math.PI * radius
  const strokeDashoffset = circumference - (caloriePct / 100) * circumference

  const maxWeekly = Math.max(...weeklyIntake.map((item) => Math.max(item.calories, item.goal)))

  return (
    <section className="card nutrition-panel" aria-labelledby="nutrition-overview-heading">
      <div className="nutrition-panel__header">
        <div>
          <h2 id="nutrition-overview-heading" className="nutrition-panel__title">
            Nutrition Overview
          </h2>
          <p className="nutrition-panel__subtitle">
            Today&apos;s intake summary and 7-day calorie adherence
          </p>
        </div>
        <span className="badge badge--safe">On Track</span>
      </div>

      <div className="nutrition-panel__main">
        <div className="calorie-ring">
          <svg viewBox="0 0 140 140" className="calorie-ring__svg" role="img" aria-label={`${caloriePct}% of daily calorie goal consumed`}>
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
            <span className="calorie-ring__value">{caloriesConsumed.toLocaleString()}</span>
            <span className="calorie-ring__unit">of {caloriesGoal.toLocaleString()} kcal</span>
            <span className="calorie-ring__remaining">{remaining} kcal left</span>
          </div>
        </div>

        <div className="macro-list">
          {macros.map((macro) => {
            const pct = Math.min(100, Math.round((macro.current / macro.goal) * 100))
            return (
              <div key={macro.id} className="macro-item">
                <div className="macro-item__labels">
                  <span className="macro-item__name">{macro.label}</span>
                  <span className="macro-item__amount">
                    <strong>{macro.current}</strong> / {macro.goal} {macro.unit}
                  </span>
                </div>
                <div className="progress-track">
                  <div
                    className="progress-fill"
                    style={{ width: `${pct}%`, backgroundColor: macro.color }}
                  />
                </div>
              </div>
            )
          })}

          <div className="hydration-row">
            <span className="hydration-row__label">
              <Icon name="droplet" size={15} />
              Hydration
            </span>
            <span className="hydration-row__value">
              {hydrationLiters} L / {hydrationGoal} L ({hydrationPct}%)
            </span>
          </div>
        </div>
      </div>

      <div className="nutrition-panel__divider" />

      <div className="nutrition-panel__bottom">
        <div className="weekly-chart">
          <div className="weekly-chart__header">
            <h3 className="nutrition-subhead">7-Day Calorie Trend</h3>
            <span className="weekly-chart__goal">Target: {caloriesGoal.toLocaleString()} kcal</span>
          </div>
          <div className="weekly-chart__bars">
            {weeklyIntake.map((entry) => {
              const barHeight = Math.round((entry.calories / maxWeekly) * 100)
              const isToday = entry.day === 'Sun'
              return (
                <div key={entry.day} className="weekly-bar">
                  <div className="weekly-bar__track" title={`${entry.day}: ${entry.calories} kcal`}>
                    <div
                      className={`weekly-bar__fill ${isToday ? 'weekly-bar__fill--today' : ''}`}
                      style={{ height: `${barHeight}%` }}
                    />
                  </div>
                  <span className="weekly-bar__day">{entry.day}</span>
                </div>
              )
            })}
          </div>
        </div>

        <div className="micro-grid-wrap">
          <h3 className="nutrition-subhead">Key Micronutrients</h3>
          <div className="micro-grid">
            {micronutrients.map((item) => (
              <div key={item.label} className="micro-chip">
                <div className="micro-chip__top">
                  <span className="micro-chip__label">{item.label}</span>
                  <span className="micro-chip__pct">{item.percent}%</span>
                </div>
                <span className="micro-chip__amount">{item.amount}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
