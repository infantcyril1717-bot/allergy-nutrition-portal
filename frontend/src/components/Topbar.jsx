import { useEffect, useRef, useState } from 'react'
import { Icon } from './Icons'
import './Topbar.css'

export function Topbar({
  searchQuery,
  onSearchChange,
  onSearchSubmit,
  onMenuToggle,
  isMenuOpen,
  userProfile,
  activePage,
  warnings,
  onDismissWarning,
  onOpenProfile,
  onOpenAlerts,
}) {
  const [alertsOpen, setAlertsOpen] = useState(false)
  const alertsRef = useRef(null)

  useEffect(() => {
    if (!alertsOpen) return

    const handleClickOutside = (event) => {
      if (alertsRef.current && !alertsRef.current.contains(event.target)) {
        setAlertsOpen(false)
      }
    }

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setAlertsOpen(false)
      }
    }

    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [alertsOpen])

  const handleSearchKeyDown = (event) => {
    if (event.key === 'Enter' && onSearchSubmit) {
      onSearchSubmit()
    }
  }

  return (
    <header className="topbar">
      <div className="topbar__left">
        <button
          type="button"
          className="topbar__menu-btn"
          onClick={onMenuToggle}
          aria-label="Open navigation menu"
          aria-expanded={isMenuOpen}
        >
          <Icon name="menu" size={20} />
        </button>

        <div className="topbar__search">
          <Icon name="search" size={16} className="topbar__search-icon" />
          <label htmlFor="portal-search" className="sr-only">
            Search meal plans, foods, or allergens
          </label>
          <input
            id="portal-search"
            type="search"
            className="topbar__search-input"
            placeholder="Search meal plans, safe foods, or allergens..."
            value={searchQuery}
            onChange={(event) => onSearchChange(event.target.value)}
            onKeyDown={handleSearchKeyDown}
          />
        </div>
      </div>

      <div className="topbar__right">
        <div className="topbar__alerts" ref={alertsRef}>
          <button
            type="button"
            className={`topbar__icon-btn ${alertsOpen ? 'topbar__icon-btn--active' : ''}`}
            onClick={() => setAlertsOpen((open) => !open)}
            aria-label={`View allergy alerts (${warnings.length} active)`}
            aria-expanded={alertsOpen}
            aria-haspopup="true"
            title="Allergy warnings"
          >
            <Icon name="bell" size={18} />
            {warnings.length > 0 && <span className="topbar__dot">{warnings.length}</span>}
          </button>

          {alertsOpen && (
            <div className="alerts-popover" role="region" aria-label="Active allergy alerts">
              <div className="alerts-popover__header">
                <span className="alerts-popover__title">
                  Allergy Alerts ({warnings.length})
                </span>
                <button
                  type="button"
                  className="btn btn--ghost alerts-popover__link"
                  onClick={() => {
                    setAlertsOpen(false)
                    onOpenAlerts()
                  }}
                >
                  View section
                </button>
              </div>

              {warnings.length === 0 ? (
                <p className="alerts-popover__empty">
                  All active warnings have been marked as reviewed.
                </p>
              ) : (
                <ul className="alerts-popover__list">
                  {warnings.map((warning) => (
                    <li key={warning.id} className="alerts-popover__item">
                      <div className="alerts-popover__item-top">
                        <span
                          className={`badge ${
                            warning.severity === 'Severe' ? 'badge--danger' : 'badge--warn'
                          }`}
                        >
                          {warning.allergen} · {warning.severity}
                        </span>
                        <span className="alerts-popover__time">{warning.updatedAt}</span>
                      </div>
                      <p className="alerts-popover__item-title">{warning.title}</p>
                      <button
                        type="button"
                        className="alerts-popover__dismiss"
                        onClick={() => onDismissWarning(warning.id)}
                      >
                        Mark Reviewed
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <button
          type="button"
          className={`topbar__profile ${activePage === 'profile' ? 'topbar__profile--active' : ''}`}
          onClick={onOpenProfile}
          aria-label="Open my profile"
          aria-current={activePage === 'profile' ? 'page' : undefined}
        >
          <span className="topbar__avatar" aria-hidden="true">
            {userProfile.initials}
          </span>
          <span className="topbar__profile-info">
            <span className="topbar__profile-name">{userProfile.name}</span>
            <span className="topbar__profile-role">{userProfile.role}</span>
          </span>
        </button>
      </div>
    </header>
  )
}
