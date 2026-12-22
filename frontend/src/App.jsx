import { useState } from 'react'
import { Sidebar } from './components/Sidebar'
import { Topbar } from './components/Topbar'
import {
  ALLERGY_PROFILE,
  ALLERGY_WARNINGS,
  FOOD_CATALOGUE,
  NAV_ITEMS,
  NUTRITION_OVERVIEW,
  PROFESSIONAL_REVIEWS,
  RECENT_MEAL_PLANS,
  SUMMARY_CARDS,
  USER_PROFILE,
} from './data/mockData'
import { Dashboard } from './pages/Dashboard'
import {
  AllergiesPage,
  FoodCataloguePage,
  NutritionPlansPage,
  ProfessionalReviewPage,
  ProfilePage,
  SettingsPage,
} from './pages/SubPages'
import './App.css'

function App() {
  const [activePage, setActivePage] = useState('dashboard')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [warnings, setWarnings] = useState(ALLERGY_WARNINGS)
  const [preferences, setPreferences] = useState({
    allergyAlerts: true,
    reviewNotifications: true,
    weeklySummary: false,
  })

  const handleDismissWarning = (warningId) => {
    setWarnings((prev) => prev.filter((item) => item.id !== warningId))
  }

  const handleRestoreWarnings = () => {
    setWarnings(ALLERGY_WARNINGS)
  }

  const handleTogglePreference = (key) => {
    setPreferences((prev) => ({ ...prev, [key]: !prev[key] }))
  }

  const handleSelectPage = (pageId) => {
    setActivePage(pageId)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleOpenAlerts = () => {
    setActivePage('dashboard')
    window.requestAnimationFrame(() => {
      window.setTimeout(() => {
        const section = document.getElementById('allergy-warnings-section')
        if (section) {
          section.scrollIntoView({ behavior: 'smooth', block: 'start' })
        }
      }, 40)
    })
  }

  const handleSearchSubmit = () => {
    if (searchQuery.trim() && (activePage === 'profile' || activePage === 'settings')) {
      handleSelectPage('dashboard')
    }
  }

  const renderPage = () => {
    switch (activePage) {
      case 'profile':
        return <ProfilePage userProfile={USER_PROFILE} />
      case 'allergies':
        return <AllergiesPage allergies={ALLERGY_PROFILE} searchQuery={searchQuery} />
      case 'catalogue':
        return <FoodCataloguePage foods={FOOD_CATALOGUE} searchQuery={searchQuery} />
      case 'plans':
        return <NutritionPlansPage mealPlans={RECENT_MEAL_PLANS} searchQuery={searchQuery} />
      case 'review':
        return <ProfessionalReviewPage reviews={PROFESSIONAL_REVIEWS} searchQuery={searchQuery} />
      case 'settings':
        return (
          <SettingsPage preferences={preferences} onTogglePreference={handleTogglePreference} />
        )
      case 'dashboard':
      default:
        return (
          <Dashboard
            userProfile={USER_PROFILE}
            summaryCards={SUMMARY_CARDS}
            warnings={warnings}
            onDismissWarning={handleDismissWarning}
            onRestoreWarnings={handleRestoreWarnings}
            nutritionData={NUTRITION_OVERVIEW}
            mealPlans={RECENT_MEAL_PLANS}
            searchQuery={searchQuery}
            onNavigate={handleSelectPage}
          />
        )
    }
  }

  return (
    <div className="app-shell">
      <Sidebar
        navItems={NAV_ITEMS}
        activePage={activePage}
        onSelectPage={handleSelectPage}
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        assignedDietitian={USER_PROFILE.assignedDietitian}
      />

      <div className="app-shell__main">
        <Topbar
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          onSearchSubmit={handleSearchSubmit}
          onMenuToggle={() => setSidebarOpen((open) => !open)}
          isMenuOpen={sidebarOpen}
          userProfile={USER_PROFILE}
          activePage={activePage}
          warnings={warnings}
          onDismissWarning={handleDismissWarning}
          onOpenProfile={() => handleSelectPage('profile')}
          onOpenAlerts={handleOpenAlerts}
        />

        <main className="app-shell__content">{renderPage()}</main>
      </div>
    </div>
  )
}

export default App
