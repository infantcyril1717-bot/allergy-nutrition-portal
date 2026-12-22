import { useState } from 'react'
import { Icon } from '../components/Icons'
import { RecentMealPlans } from '../components/RecentMealPlans'
import './SubPages.css'

export function ProfilePage({ userProfile }) {
  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">My Profile</h1>
        <p className="subpage__subtitle">Personal health details, dietary preferences, and care team contact</p>
      </div>

      <section className="card profile-hero">
        <span className="profile-hero__avatar" aria-hidden="true">
          {userProfile.initials}
        </span>
        <div>
          <h2 className="profile-hero__name">{userProfile.name}</h2>
          <p className="profile-hero__meta">
            {userProfile.role} · {userProfile.email}
          </p>
        </div>
        <span className="badge badge--safe profile-hero__badge">Active Member</span>
      </section>

      <div className="subpage__grid-2">
        <section className="card info-card">
          <h3 className="info-card__title">Personal Measurements</h3>
          <dl className="detail-list">
            <div className="detail-list__row">
              <dt>Age</dt>
              <dd>{userProfile.age} years</dd>
            </div>
            <div className="detail-list__row">
              <dt>Height</dt>
              <dd>{userProfile.height}</dd>
            </div>
            <div className="detail-list__row">
              <dt>Weight</dt>
              <dd>{userProfile.weight}</dd>
            </div>
            <div className="detail-list__row">
              <dt>Daily Calorie Target</dt>
              <dd>{userProfile.dailyCalorieGoal.toLocaleString()} kcal</dd>
            </div>
          </dl>
        </section>

        <section className="card info-card">
          <h3 className="info-card__title">Nutrition & Care Team</h3>
          <dl className="detail-list">
            <div className="detail-list__row">
              <dt>Dietary Preference</dt>
              <dd>{userProfile.dietaryPreference}</dd>
            </div>
            <div className="detail-list__row">
              <dt>Primary Goal</dt>
              <dd>{userProfile.primaryGoal}</dd>
            </div>
            <div className="detail-list__row">
              <dt>Assigned Dietitian</dt>
              <dd>{userProfile.assignedDietitian}</dd>
            </div>
            <div className="detail-list__row">
              <dt>Emergency Contact</dt>
              <dd>{userProfile.emergencyContact}</dd>
            </div>
          </dl>
        </section>
      </div>
    </div>
  )
}

export function AllergiesPage({ allergies, searchQuery = '' }) {
  const normalizedQuery = searchQuery.trim().toLowerCase()
  const filteredAllergies = allergies.filter(
    (item) =>
      !normalizedQuery ||
      item.name.toLowerCase().includes(normalizedQuery) ||
      item.category.toLowerCase().includes(normalizedQuery) ||
      item.severity.toLowerCase().includes(normalizedQuery) ||
      item.reaction.toLowerCase().includes(normalizedQuery) ||
      item.avoidNotes.toLowerCase().includes(normalizedQuery),
  )

  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">My Allergies</h1>
        <p className="subpage__subtitle">
          Recorded food allergies and intolerances used to flag meal plans and ingredients
        </p>
      </div>

      {filteredAllergies.length === 0 ? (
        <div className="card subpage__empty">No recorded allergies match your search.</div>
      ) : (
        <div className="allergy-cards-grid">
          {filteredAllergies.map((item) => {
            const isSevere = item.severity === 'Severe'
            return (
              <article key={item.id} className="card allergy-profile-card">
                <div className="allergy-profile-card__top">
                  <span className="allergy-profile-card__icon" aria-hidden="true">
                    <Icon name="shieldAlert" size={18} />
                  </span>
                  <span className={`badge ${isSevere ? 'badge--danger' : 'badge--warn'}`}>
                    {item.severity}
                  </span>
                </div>
                <h2 className="allergy-profile-card__name">{item.name}</h2>
                <p className="allergy-profile-card__category">
                  {item.category} · Recorded {item.diagnosed}
                </p>
                <div className="allergy-profile-card__block">
                  <span className="allergy-profile-card__label">Typical Reaction</span>
                  <p>{item.reaction}</p>
                </div>
                <div className="allergy-profile-card__block">
                  <span className="allergy-profile-card__label">Avoidance Guidance</span>
                  <p>{item.avoidNotes}</p>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}

export function FoodCataloguePage({ foods, searchQuery = '' }) {
  const [safetyFilter, setSafetyFilter] = useState('All')
  const normalizedQuery = searchQuery.trim().toLowerCase()

  const filteredFoods = foods.filter((food) => {
    const matchesSafety = safetyFilter === 'All' || food.safety === safetyFilter
    const matchesQuery =
      !normalizedQuery ||
      food.name.toLowerCase().includes(normalizedQuery) ||
      food.category.toLowerCase().includes(normalizedQuery) ||
      food.safety.toLowerCase().includes(normalizedQuery) ||
      food.note.toLowerCase().includes(normalizedQuery)
    return matchesSafety && matchesQuery
  })

  const getBadgeClass = (safety) => {
    if (safety === 'Safe') return 'badge--safe'
    if (safety === 'Avoid') return 'badge--danger'
    return 'badge--warn'
  }

  return (
    <div className="subpage">
      <div className="subpage__header subpage__header--row">
        <div>
          <h1 className="subpage__title">Food Catalogue</h1>
          <p className="subpage__subtitle">
            Browse sample foods checked against your active allergy profile
          </p>
        </div>

        <div className="plans-panel__filters" role="group" aria-label="Filter foods by safety">
          {['All', 'Safe', 'Caution', 'Avoid'].map((filter) => (
            <button
              key={filter}
              type="button"
              className={`filter-pill ${safetyFilter === filter ? 'filter-pill--active' : ''}`}
              onClick={() => setSafetyFilter(filter)}
              aria-pressed={safetyFilter === filter}
            >
              {filter}
            </button>
          ))}
        </div>
      </div>

      {filteredFoods.length === 0 ? (
        <div className="card subpage__empty">No food items match your search or filter.</div>
      ) : (
        <div className="food-grid">
          {filteredFoods.map((food) => (
            <article key={food.id} className="card food-card">
              <div className="food-card__top">
                <span className="food-card__category">{food.category}</span>
                <span className={`badge ${getBadgeClass(food.safety)}`}>{food.safety}</span>
              </div>
              <h2 className="food-card__name">{food.name}</h2>
              <p className="food-card__macros">
                {food.calories} kcal · {food.protein} protein per serving
              </p>
              <p className="food-card__note">{food.note}</p>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}

export function NutritionPlansPage({ mealPlans, searchQuery }) {
  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">Nutrition Plans</h1>
        <p className="subpage__subtitle">
          Track active weekly menus, allergen clearance status, and dietitian sign-offs
        </p>
      </div>
      <RecentMealPlans plans={mealPlans} searchQuery={searchQuery} />
    </div>
  )
}

export function ProfessionalReviewPage({ reviews, searchQuery = '' }) {
  const normalizedQuery = searchQuery.trim().toLowerCase()
  const filteredReviews = reviews.filter(
    (review) =>
      !normalizedQuery ||
      review.reviewer.toLowerCase().includes(normalizedQuery) ||
      review.specialty.toLowerCase().includes(normalizedQuery) ||
      review.planName.toLowerCase().includes(normalizedQuery) ||
      review.status.toLowerCase().includes(normalizedQuery) ||
      review.summary.toLowerCase().includes(normalizedQuery),
  )

  const getBadgeClass = (status) => {
    if (status === 'Approved') return 'badge--safe'
    if (status === 'Needs Revision') return 'badge--danger'
    return 'badge--warn'
  }

  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">Professional Review</h1>
        <p className="subpage__subtitle">
          Feedback and scheduled consultations with registered dietitians
        </p>
      </div>

      {filteredReviews.length === 0 ? (
        <div className="card subpage__empty">No review items match your search.</div>
      ) : (
        <div className="review-list">
          {filteredReviews.map((review) => (
            <article key={review.id} className="card review-card">
              <div className="review-card__top">
                <div>
                  <h2 className="review-card__reviewer">{review.reviewer}</h2>
                  <p className="review-card__specialty">{review.specialty}</p>
                </div>
                <span className={`badge ${getBadgeClass(review.status)}`}>{review.status}</span>
              </div>
              <p className="review-card__plan">
                <strong>Plan:</strong> {review.planName}
              </p>
              <p className="review-card__summary">{review.summary}</p>
              <span className="review-card__date">{review.date}</span>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}

export function SettingsPage({ preferences, onTogglePreference }) {
  return (
    <div className="subpage">
      <div className="subpage__header">
        <h1 className="subpage__title">Settings</h1>
        <p className="subpage__subtitle">
          Local portal notification preferences (sample UI only, not yet connected to a backend)
        </p>
      </div>

      <section className="card info-card settings-card">
        <h2 className="info-card__title">Notification Preferences</h2>
        <div className="settings-list">
          <label className="settings-row">
            <div>
              <span className="settings-row__title">High-severity allergy warnings</span>
              <span className="settings-row__desc">Highlight ingredients flagged against severe allergies</span>
            </div>
            <input
              type="checkbox"
              checked={preferences.allergyAlerts}
              onChange={() => onTogglePreference('allergyAlerts')}
            />
          </label>
          <label className="settings-row">
            <div>
              <span className="settings-row__title">Dietitian review updates</span>
              <span className="settings-row__desc">Notify when a meal plan status changes</span>
            </div>
            <input
              type="checkbox"
              checked={preferences.reviewNotifications}
              onChange={() => onTogglePreference('reviewNotifications')}
            />
          </label>
          <label className="settings-row">
            <div>
              <span className="settings-row__title">Weekly nutrition summary</span>
              <span className="settings-row__desc">Receive a digest of weekly calories and fiber intake</span>
            </div>
            <input
              type="checkbox"
              checked={preferences.weeklySummary}
              onChange={() => onTogglePreference('weeklySummary')}
            />
          </label>
        </div>
      </section>
    </div>
  )
}
