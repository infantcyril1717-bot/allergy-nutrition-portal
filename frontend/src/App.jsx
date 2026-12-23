import { useState } from 'react'
import { AuthProvider, useAuth } from './context/AuthContext'
import { Sidebar } from './components/Sidebar'
import { Topbar } from './components/Topbar'
import { AllergiesPage } from './pages/AllergiesPage'
import { AuthPage } from './pages/AuthPage'
import { FoodTrackerPage } from './pages/FoodTrackerPage'
import { LiveDashboard } from './pages/LiveDashboard'
import {
  LiveClientReviewsPage,
  LiveFoodCataloguePage,
  LiveProfilePage,
  LiveSettingsPage,
} from './pages/LiveSubPages'
import { RecommendationsPage } from './pages/RecommendationsPage'
import {
  TrainerClientsPage,
  TrainerDashboard,
  TrainerReviewsPage,
} from './pages/TrainerPages'
import { getInitials } from './utils/formatters'
import './components/PortalUI.css'
import './App.css'

const CLIENT_NAV = [
  { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
  { id: 'tracker', label: 'Daily Food Log', icon: 'utensils' },
  { id: 'plans', label: 'AI/ML Meal Plans', icon: 'sparkles' },
  { id: 'allergies', label: 'My Allergies', icon: 'shieldAlert' },
  { id: 'catalogue', label: 'Food Catalogue', icon: 'calendar' },
  { id: 'review', label: 'Professional Review', icon: 'clipboardCheck' },
  { id: 'profile', label: 'My Profile', icon: 'user' },
  { id: 'settings', label: 'Settings', icon: 'settings' },
]

const TRAINER_NAV = [
  { id: 'trainer-dashboard', label: 'Trainer Dashboard', icon: 'dashboard' },
  { id: 'trainer-clients', label: 'Assigned Clients', icon: 'users' },
  { id: 'trainer-reviews', label: 'Review Queue', icon: 'clipboardCheck' },
  { id: 'catalogue', label: 'Food Catalogue', icon: 'utensils' },
  { id: 'profile', label: 'My Profile', icon: 'user' },
  { id: 'settings', label: 'Settings', icon: 'settings' },
]

function PortalShell() {
  const { user, profile, initializing, logout } = useAuth()
  const isTrainer = user?.role === 'trainer'
  const navItems = isTrainer ? TRAINER_NAV : CLIENT_NAV
  const defaultPage = isTrainer ? 'trainer-dashboard' : 'dashboard'

  const [activePage, setActivePage] = useState(defaultPage)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedClientId, setSelectedClientId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  if (initializing) {
    return (
      <div className="auth-page">
        <div className="card loading-state">Checking your session...</div>
      </div>
    )
  }

  if (!user) {
    return <AuthPage />
  }

  const effectivePage = navItems.some((n) => n.id === activePage) ? activePage : defaultPage
  const triggerRefresh = () => setRefreshKey((k) => k + 1)

  const handleSelectPage = (pageId) => {
    setActivePage(pageId)
    if (pageId !== 'trainer-clients') setSelectedClientId(null)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleSelectClient = (clientId) => {
    setSelectedClientId(clientId)
    setActivePage('trainer-clients')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const topbarProfile = {
    name: profile?.name || user.name,
    initials: getInitials(profile?.name || user.name),
    role: isTrainer ? 'Trainer / Dietitian' : 'Client Member',
  }

  const allergyWarnings =
    !isTrainer && profile?.allergies_count > 0
      ? [
          {
            id: 'active-blocking',
            allergen: `${profile.allergies_count} Declared`,
            severity: 'Severe',
            title: 'AI/ML allergy-safety blocking active',
            description:
              'USDA SR Legacy nutrient data cannot verify allergen absence. Meal drafts remain blocked until independent evidence is integrated.',
            updatedAt: 'Active',
          },
        ]
      : []

  const renderPage = () => {
    if (isTrainer) {
      switch (effectivePage) {
        case 'trainer-clients':
          return (
            <TrainerClientsPage
              selectedClientId={selectedClientId}
              onSelectClient={setSelectedClientId}
            />
          )
        case 'trainer-reviews':
          return <TrainerReviewsPage />
        case 'catalogue':
          return <LiveFoodCataloguePage searchQuery={searchQuery} />
        case 'profile':
          return <LiveProfilePage onDataChange={triggerRefresh} />
        case 'settings':
          return <LiveSettingsPage />
        case 'trainer-dashboard':
        default:
          return (
            <TrainerDashboard
              onNavigate={handleSelectPage}
              onSelectClient={handleSelectClient}
            />
          )
      }
    }

    switch (effectivePage) {
      case 'tracker':
        return <FoodTrackerPage onDataChange={triggerRefresh} />
      case 'plans':
        return <RecommendationsPage onNavigate={handleSelectPage} onDataChange={triggerRefresh} />
      case 'allergies':
        return <AllergiesPage searchQuery={searchQuery} onDataChange={triggerRefresh} />
      case 'catalogue':
        return <LiveFoodCataloguePage searchQuery={searchQuery} />
      case 'review':
        return <LiveClientReviewsPage />
      case 'profile':
        return <LiveProfilePage onDataChange={triggerRefresh} />
      case 'settings':
        return <LiveSettingsPage />
      case 'dashboard':
      default:
        return <LiveDashboard onNavigate={handleSelectPage} refreshKey={refreshKey} />
    }
  }

  return (
    <div className="app-shell">
      <Sidebar
        navItems={navItems}
        activePage={effectivePage}
        onSelectPage={handleSelectPage}
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        careTitle={isTrainer ? 'Workspace Role' : 'Care Team'}
        careName={
          isTrainer
            ? profile?.specialty || 'Professional Reviewer'
            : profile?.assigned_trainer?.name || 'No trainer assigned yet'
        }
        careMeta={
          isTrainer
            ? 'Assigned clients only'
            : profile?.assigned_trainer?.email || 'Share your email with your trainer'
        }
        onLogout={() => logout('')}
      />

      <div className="app-shell__main">
        <Topbar
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          onSearchSubmit={() => {
            if (searchQuery.trim() && (effectivePage === 'profile' || effectivePage === 'settings')) {
              handleSelectPage('catalogue')
            }
          }}
          onMenuToggle={() => setSidebarOpen((open) => !open)}
          isMenuOpen={sidebarOpen}
          userProfile={topbarProfile}
          activePage={effectivePage}
          warnings={allergyWarnings}
          onDismissWarning={() => handleSelectPage('allergies')}
          onOpenProfile={() => handleSelectPage('profile')}
          onOpenAlerts={() => handleSelectPage('allergies')}
        />

        <main className="app-shell__content">{renderPage()}</main>
      </div>
    </div>
  )
}

function App() {
  return (
    <AuthProvider>
      <PortalShell />
    </AuthProvider>
  )
}

export default App
