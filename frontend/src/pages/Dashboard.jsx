import { AllergyWarnings } from '../components/AllergyWarnings'
import { NutritionOverview } from '../components/NutritionOverview'
import { RecentMealPlans } from '../components/RecentMealPlans'
import { SummaryCard } from '../components/SummaryCard'
import './Dashboard.css'

export function Dashboard({
  userProfile,
  summaryCards,
  warnings,
  onDismissWarning,
  onRestoreWarnings,
  nutritionData,
  mealPlans,
  searchQuery,
  onNavigate,
}) {
  const firstName = userProfile.name.split(' ')[0]

  return (
    <div className="dashboard">
      <div className="dashboard__welcome">
        <div>
          <h1 className="dashboard__title">Welcome back, {firstName}</h1>
          <p className="dashboard__subtitle">
            Here is your allergy-safe nutrition overview and latest dietitian review updates.
          </p>
        </div>
        <div className="dashboard__actions">
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => onNavigate('catalogue')}
          >
            Browse Food Catalogue
          </button>
          <button
            type="button"
            className="btn btn--primary"
            onClick={() => onNavigate('plans')}
          >
            View Nutrition Plans
          </button>
        </div>
      </div>

      <section className="dashboard__summary-grid" aria-label="Dashboard summary metrics">
        {summaryCards.map((card) => (
          <SummaryCard
            key={card.id}
            label={card.label}
            value={card.value}
            trend={card.trend}
            trendType={card.trendType}
            icon={card.icon}
            accent={card.accent}
          />
        ))}
      </section>

      <div className="dashboard__main-grid">
        <NutritionOverview data={nutritionData} />
        <AllergyWarnings
          warnings={warnings}
          onDismiss={onDismissWarning}
          onRestore={onRestoreWarnings}
          onViewAllergies={() => onNavigate('allergies')}
        />
      </div>

      <RecentMealPlans plans={mealPlans} searchQuery={searchQuery} compact />
    </div>
  )
}
